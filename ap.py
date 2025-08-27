import streamlit as st
import streamlit.components.v1 as components
import json 
import os 
from a2 import run_pipeline

st.set_page_config(page_title="Quantum + Classical VRP", layout="wide", page_icon="🚚")

st.markdown(
    """
    <style>
    .stButton>button {
        background-color: #4CAF50;
        color: white;
        font-weight: bold;
        border-radius: 10px;
        padding: 0.6em 1.2em;
    }
    .stButton>button:hover {
        background-color: #45a049;
        color: #fff;
    }
    .result-box {
        padding: 1em;
        border-radius: 10px;
        background-color: #f8f9fa;
        margin-bottom: 1em;
    }
    </style>
    """,
    unsafe_allow_html=True
)

st.title("🚚 Quantum + Classical Vehicle Routing Optimizer")

st.markdown(
    """
    <p style='font-size:18px;'>
    Solve the <b>Vehicle Routing Problem (VRP)</b> using a hybrid <b>Quantum–Classical approach</b>. 
    This app assigns customers to vehicles (capacity-aware), finds optimized routes (QAOA if available, else classical), 
    and visualizes them on an interactive map.
    </p>
    """,
    unsafe_allow_html=True
)

st.sidebar.header("⚙ Input Parameters")

num_customers = st.sidebar.number_input("Number of Customers", 1, 20, 6) 
num_vehicles = st.sidebar.number_input("Number of Vehicles", 1, 10, 2)
capacity = st.sidebar.number_input("Vehicle Capacity", 1, 20, 4)

st.sidebar.markdown("---") 
st.sidebar.subheader("📍 Depot Coordinates") 
depot_lon = st.sidebar.number_input("Depot Longitude", value=80.6350) 
depot_lat = st.sidebar.number_input("Depot Latitude", value=16.5062)

customers, demands = [], []

st.sidebar.markdown("---") 
st.sidebar.subheader("👥 Customers")
for i in range(num_customers): 
    lon = st.sidebar.number_input(f"Customer {i} Longitude", value=80.64 + i*0.002, key=f"lon{i}") 
    lat = st.sidebar.number_input(f"Customer {i} Latitude", value=16.51 + i*0.002, key=f"lat{i}")
    demand = st.sidebar.number_input(f"Demand {i}", 1, 10, 1, key=f"dem{i}") 
    customers.append([lon, lat]) 
    demands.append(demand)

if st.button("🚀 Run Optimization"): 
    data = { 
        "depot": [depot_lon, depot_lat], 
        "customers": customers, 
        "demands": demands,
        "num_vehicles": num_vehicles,
        "vehicle_capacity": capacity
    }

    try:
        with st.spinner("🔄 Running Quantum + Classical Pipeline... Please wait"):
            result = run_pipeline(data)

        if not isinstance(result, dict):
            raise ValueError("Pipeline did not return a dictionary.")

        required_keys = ["clusters", "routes", "map"]
        for key in required_keys:
            if key not in result:
                raise KeyError(f"Missing key in result: {key}")

        st.success("✨ Optimization Completed Successfully!")

        with st.expander("📊 Cluster Assignments (Vehicle → Customers)", expanded=True):
            st.json(result["clusters"])

        with st.expander("🚛 Optimized Routes per Vehicle", expanded=False):
            st.json(result["routes"])

        with st.expander("🗺 Interactive Route Map", expanded=True):
            if os.path.exists(result["map"]):
                with open(result["map"], "r", encoding="utf-8") as f:
                    html_data = f.read()
                components.html(html_data, height=600)
            else:
                st.error("Map file not found. Please check pipeline output.")

        st.markdown("### 📈 Key Insights")
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Vehicles Used", len(result["routes"]))
        with col2:
            st.metric("Total Customers", len(customers))
        with col3:
            st.metric("Capacity per Vehicle", capacity)

    except Exception as e:
        st.error(f"❌ An error occurred while running optimization: {e}")