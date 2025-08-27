import streamlit as st
import streamlit.components.v1 as components
import json
import os
from a2 import run_pipeline

st.set_page_config(page_title="Quantum + Classical VRP", layout="wide")

st.title("Quantum-Inspired Fleet optimization for Logistics")

st.markdown("""
This app solves the *Vehicle Routing Problem (VRP)* using a hybrid *Quantum-Classical approach*.  
It assigns customers to vehicles (capacity-aware), finds optimized routes (QAOA if available, else classical), and plots them on a map.  
""")

# ----------------------------
# Input Section
# ----------------------------
st.sidebar.header("Input Parameters")

num_customers = st.sidebar.number_input("Number of Customers", 1, 20, 6)
num_vehicles = st.sidebar.number_input("Number of Vehicles", 1, 10, 2)
capacity = st.sidebar.number_input("Vehicle Capacity", 1, 20, 4)

st.subheader("Depot Coordinates")
depot_lon = st.number_input("Depot Longitude", value=80.6350)
depot_lat = st.number_input("Depot Latitude", value=16.5062)

customers = []
demands = []

st.subheader("Customers")
for i in range(num_customers):
    lon = st.number_input(f"Customer {i} Longitude", value=80.64 + i*0.002, key=f"lon{i}")
    lat = st.number_input(f"Customer {i} Latitude", value=16.51 + i*0.002, key=f"lat{i}")
    demand = st.number_input(f"Demand {i}", 1, 10, 1, key=f"dem{i}")
    customers.append([lon, lat])
    demands.append(demand)

# ----------------------------
# Run Solver
# ----------------------------
if st.button("🚀 Solve VRP"):
    data = {
        "depot": [depot_lon, depot_lat],
        "customers": customers,
        "demands": demands,
        "num_vehicles": num_vehicles,
        "vehicle_capacity": capacity
    }
    result = run_pipeline(data)

    st.success("Solution Generated ✅")
    st.write("### 📊 Clusters (Vehicle → Customer indices)")
    st.json(result["clusters"])
    st.write("### 🚛 Routes per Vehicle")
    st.json(result["routes"])

    # Display map inline
    st.write("### 🗺 Optimized Routes Map")
    with open(result["map"], "r", encoding="utf-8") as f:
        html_data = f.read()
    components.html(html_data, height=600)