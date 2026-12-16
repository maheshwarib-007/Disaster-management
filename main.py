from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import pandas as pd
import networkx as nx

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

NODE_COORDS = {
    "Z1": [13.0827, 80.2707],
    "Z2": [13.0500, 80.2100],
    "Z3": [13.0100, 80.2200],
    "N1": [13.0600, 80.2500],
    "S1": [13.0700, 80.2600],
    "S2": [13.0300, 80.2400],
    "E1": [13.0900, 80.2800]
}

@app.get("/api/dashboard")
def get_dashboard_data():
    df_zones = pd.read_csv("zones.csv")
    df_shelters = pd.read_csv("shelters.csv")
    df_roads = pd.read_csv("roads.csv")

    alerts = []
    zone_results = []
    
    # 1. Predict Disaster Risk using ALL 4 Parameters
    for _, zone in df_zones.iterrows():
        rainfall = float(zone.get('rainfall_mm', 0))
        water_level = float(zone.get('water_level_m', 0))
        elevation = float(zone.get('elevation_m', 10))
        population = float(zone.get('population_density', 0))
        
        # Risk Score combining Rainfall, Water Level, Elevation, and Population
        risk_score = (rainfall * 0.3) + (water_level * 15) + (population / 500) - (elevation * 2.5)
        risk_level = "HIGH" if risk_score > 50 else "LOW"
        
        zone_results.append({
            "id": zone['zone_id'],
            "name": zone['zone_name'],
            "risk": risk_level,
            "risk_score": round(risk_score, 1),
            "rainfall_mm": rainfall,
            "water_level_m": water_level,
            "elevation_m": elevation,
            "population_density": population,
            "lat": float(zone['lat']),
            "lng": float(zone['lng'])
        })

        if risk_level == "HIGH":
            alerts.append(f"CRITICAL: {zone['zone_name']} ({zone['zone_id']}) predicted HIGH risk!")

    # 2. Road Network Graph
    G = nx.Graph()
    safe_roads, blocked_roads = [], []

    for _, road in df_roads.iterrows():
        r_id = str(road['road_id'])
        if str(road['status']).strip().lower() == 'open':
            G.add_edge(str(road['start_node']), str(road['end_node']), weight=float(road['distance_km']))
            safe_roads.append(r_id)
        else:
            blocked_roads.append(r_id)

    # 3. Calculate Distance (km) for ALL Shelters
    start_zone = "Z1"
    best_path = []
    shortest_dist = float('inf')
    target_shelter = None

    shelters_list = df_shelters.to_dict(orient="records")
    for s in shelters_list:
        s["available_capacity"] = s["max_capacity"] - s["current_occupancy"]
        s_id = str(s['shelter_id'])
        
        if nx.has_path(G, start_zone, s_id):
            path_len = nx.dijkstra_path_length(G, start_zone, s_id, weight='weight')
            s["distance_km"] = round(path_len, 2)
            
            if s["available_capacity"] > 0 and path_len < shortest_dist:
                shortest_dist = path_len
                best_path = nx.dijkstra_path(G, start_zone, s_id, weight='weight')
                target_shelter = s
        else:
            s["distance_km"] = "N/A"

    route_coords = [NODE_COORDS[node] for node in best_path if node in NODE_COORDS]

    blocked_road_coords, safe_road_coords = [], []
    for _, row in df_roads.iterrows():
        start, end, status = str(row['start_node']), str(row['end_node']), str(row['status']).strip().lower()
        if start in NODE_COORDS and end in NODE_COORDS:
            coords = [NODE_COORDS[start], NODE_COORDS[end]]
            if status == 'closed' or str(row['road_id']) in blocked_roads:
                blocked_road_coords.append(coords)
            else:
                safe_road_coords.append(coords)

    return {
        "alerts": alerts,
        "zones": zone_results,
        "shelters": shelters_list,
        "route": {
            "start_zone": start_zone,
            "blocked_roads": blocked_roads,
            "safe_roads": safe_roads,
            "recommended_shelter": target_shelter['name'] if target_shelter else "None",
            "facility_type": target_shelter['type'] if target_shelter else "N/A",
            "available_capacity": target_shelter['available_capacity'] if target_shelter else 0,
            "total_distance_km": round(shortest_dist, 2) if shortest_dist != float('inf') else None,
            "path_nodes": best_path,
            "coordinates": route_coords,
            "safe_road_coords": safe_road_coords,
            "blocked_road_coords": blocked_road_coords
        }
    }