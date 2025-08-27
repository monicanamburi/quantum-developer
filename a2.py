import argparse, json, math, random, sys
from typing import List, Tuple
import numpy as np
import folium, requests

# --------------------------
# Try importing Qiskit
# --------------------------
try:
    from qiskit import Aer
    from qiskit.utils import algorithm_globals
    from qiskit.algorithms import QAOA
    from qiskit.algorithms.optimizers import COBYLA
    from qiskit_optimization import QuadraticProgram
    from qiskit_optimization.algorithms import MinimumEigenOptimizer
    QISKIT_AVAILABLE = True
except Exception:
    QISKIT_AVAILABLE = False


# --------------------------
# Utilities
# --------------------------
def haversine_m(a: Tuple[float, float], b: Tuple[float, float]) -> float:
    lon1, lat1 = a; lon2, lat2 = b
    R = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1); dlambda = math.radians(lon2 - lon1)
    x = math.sin(dphi/2)*2 + math.cos(phi1)*math.cos(phi2)*math.sin(dlambda/2)*2
    return 2*R*math.asin(min(1, math.sqrt(x)))

def try_osrm_table(points: List[Tuple[float, float]]):
    coords = ";".join([f"{lon},{lat}" for lon, lat in points])
    url = f"http://router.project-osrm.org/table/v1/driving/{coords}?annotations=distance,duration"
    try:
        r = requests.get(url, timeout=10)
        r.raise_for_status()
        obj = r.json()
        dist = np.array(obj["distances"], dtype=float)
        dur = np.array(obj["durations"], dtype=float)
        return dist, dur
    except Exception:
        return None, None

def compute_distance_matrices(points: List[Tuple[float, float]]):
    dist, dur = try_osrm_table(points)
    if dist is not None:
        print("[INFO] OSRM distances fetched.")
        return dist, dur
    # fallback: haversine
    n = len(points); D = np.zeros((n, n))
    for i in range(n):
        for j in range(n):
            D[i, j] = haversine_m(points[i], points[j])
    print("[WARN] OSRM unavailable → using haversine fallback.")
    dur = D / (40000.0/3600.0)  # assume 40km/h
    return D, dur


# --------------------------
# Clustering (sweep + medoids style)
# --------------------------
def sweep_medoids_cluster(depot, customers, demands, num_vehicles, vehicle_capacity):
    def angle(idx):
        lon, lat = customers[idx]
        return math.atan2(lat - depot[1], lon - depot[0])
    order = sorted(range(len(customers)), key=angle)
    strips = np.array_split(order, num_vehicles)
    clusters = [[] for _ in range(num_vehicles)]; loads = [0]*num_vehicles
    for vi, s in enumerate(strips):
        for idx in s.tolist():
            if loads[vi]+demands[idx] <= vehicle_capacity:
                clusters[vi].append(idx); loads[vi]+=demands[idx]
    # assign unassigned
    assigned = set([i for c in clusters for i in c])
    unassigned = [i for i in range(len(customers)) if i not in assigned]
    for idx in unassigned:
        best_vi = min(range(num_vehicles), key=lambda vi: abs(loads[vi]+demands[idx]-vehicle_capacity))
        clusters[best_vi].append(idx)
    return clusters


# --------------------------
# Classical TSP (greedy + 2-opt)
# --------------------------
def greedy_tsp(D: np.ndarray):
    n = D.shape[0]
    if n==0: return []
    un = set(range(n)); tour=[0]; un.remove(0)
    while un:
        last=tour[-1]; nxt=min(un, key=lambda x:D[last,x])
        tour.append(nxt); un.remove(nxt)
    return tour

def route_length(order, D):
    return sum(D[order[i], order[i+1]] for i in range(len(order)-1))

def two_opt(order, D, iters=200):
    best=order[:]; bestlen=route_length(best,D); n=len(order)
    for _ in range(iters):
        if n<4: break
        i,k=sorted(random.sample(range(1,n-1),2))
        new=best[:i]+list(reversed(best[i:k]))+best[k:]
        newlen=route_length(new,D)
        if newlen<bestlen: best,bestlen=new,newlen
    return best


# --------------------------
# QAOA TSP (only if Qiskit available)
# --------------------------
def build_tsp_qp(D: np.ndarray):
    n=D.shape[0]; qp=QuadraticProgram()
    for i in range(n):
        for p in range(n): qp.binary_var(f"x_{i}_{p}")
    for i in range(n):
        qp.linear_constraint({f"x_{i}{p}":1 for p in range(n)},"==",1,f"cust{i}")
    for p in range(n):
        qp.linear_constraint({f"x_{i}{p}":1 for i in range(n)},"==",1,f"pos{p}")
    Q={}
    for i in range(n):
        for j in range(n):
            if i==j: continue
            for p in range(n-1):
                Q[(f"x_{i}{p}",f"x{j}{p+1}")]=Q.get((f"x{i}{p}",f"x{j}_{p+1}"),0)+D[i,j]
    qp.minimize(quadratic=Q)
    return qp

def try_qaoa(D: np.ndarray):
    try:
        qp=build_tsp_qp(D)
        backend=Aer.get_backend("aer_simulator")
        optimizer=COBYLA(maxiter=50)
        qaoa=QAOA(optimizer=optimizer,reps=1,quantum_instance=backend)
        result=MinimumEigenOptimizer(qaoa).solve(qp)
        n=D.shape[0]; pos2cust=[-1]*n
        for name,val in result.variables_dict.items():
            if name.startswith("x_") and round(val)==1:
                i,p=name.split(""); pos2cust[int(p)]=int(i)
        if any(x==-1 for x in pos2cust):
            # fill missing
            used=set([x for x in pos2cust if x!=-1])
            pool=[i for i in range(n) if i not in used]
            for k in range(n):
                if pos2cust[k]==-1: pos2cust[k]=pool.pop(0)
        return pos2cust
    except Exception as e:
        print("[WARN] QAOA failed:",e); return None


# --------------------------
# Visualization
# --------------------------
def draw_map(depot, customers, clusters_orders, out="MAP.html"):
    m=folium.Map(location=(depot[1],depot[0]),zoom_start=12)
    folium.Marker((depot[1],depot[0]),popup="Depot",icon=folium.Icon(color="green")).add_to(m)
    colors=["blue","red","purple","orange","cadetblue"]
    for vi,order in enumerate(clusters_orders):
        if not order: continue
        seq=[depot]+[customers[i] for i in order]+[depot]
        latlon=[(y,x) for x,y in seq]
        folium.PolyLine(latlon,color=colors[vi%len(colors)],weight=4).add_to(m)
        for ci in order:
            folium.CircleMarker((customers[ci][1],customers[ci][0]),radius=4,
                                popup=f"V{vi} C{ci}",fill=True).add_to(m)
    m.save(out); return out


# --------------------------
# Pipeline
# --------------------------
def run_pipeline(data):
    depot=tuple(data["depot"]); customers=[tuple(c) for c in data["customers"]]
    demands=data.get("demands",[1]*len(customers))
    num_vehicles=data.get("num_vehicles",3); vehicle_capacity=data.get("vehicle_capacity",4)

    print(f"[INFO] Depot + {len(customers)} customers, {num_vehicles} vehicles, capacity={vehicle_capacity}")
    all_nodes=[depot]+customers
    D_all,T_all=compute_distance_matrices(all_nodes)
    D=D_all[1:,1:]

    clusters=sweep_medoids_cluster(depot,customers,demands,num_vehicles,vehicle_capacity)
    print("[RESULT] Clusters:",clusters)

    cluster_orders=[]
    for vi,cl in enumerate(clusters):
        if not cl: cluster_orders.append([]); continue
        idx=np.array(cl); subD=D[np.ix_(idx,idx)]
        order=None
        if QISKIT_AVAILABLE and subD.shape[0]<=8:
            order=try_qaoa(subD)
            if order: print(f"[QAOA] Vehicle {vi} solved quantumly.")
        if order is None:
            base=greedy_tsp(subD); order=two_opt(base,subD)
            print(f"[CLASSICAL] Vehicle {vi} solved classically.")
        mapped=[cl[p] for p in order]; cluster_orders.append(mapped)
        # compute length
        seq=[0]+[i+1 for i in mapped]+[0]; length=sum(D_all[seq[i],seq[i+1]] for i in range(len(seq)-1))
        print(f"  V{vi} route: {mapped}, length ≈ {length:.1f} m")

    out=draw_map(depot,customers,cluster_orders)
    print(f"[OUTPUT] Map saved to {out}")
    return{
        "clusters":clusters,
        "routes":cluster_orders,
        "map":out
    }


# --------------------------
# CLI
# --------------------------
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--input","-i",help="Input JSON file")
    args=ap.parse_args()
    if args.input:
        with open(args.input) as f: data=json.load(f)
    else:
        print("No input file. Example JSON format is in the script comments."); sys.exit(1)
    run_pipeline(data)

if __name__=="__main__":
    main()


