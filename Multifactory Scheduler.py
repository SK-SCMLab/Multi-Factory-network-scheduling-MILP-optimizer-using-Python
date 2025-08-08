import pulp

# ----- INDEX PULP ------
plants = ['Plant 1', 'Plant 2']
dcs = ['DC1', 'DC2', 'DC3', 'DC4', 'DC5', 'DC6', 'DC7']
products = [f'Prod{i}' for i in range(1, 12)]

# ----- DATA SETUP ------
# Demand
demand = {
    ('DC1', 'Prod1'): 50,   ('DC1', 'Prod2'): 30,
    ('DC2', 'Prod3'): 40,   ('DC2', 'Prod4'): 20,
    ('DC3', 'Prod5'): 60,   ('DC4', 'Prod6'): 30,
    ('DC5', 'Prod7'): 50,   ('DC6', 'Prod8'): 40,
    ('DC7', 'Prod9'): 45,   ('DC7', 'Prod10'): 35,
    ('DC1', 'Prod11'): 25
}
for dc in dcs:
    for p in products:
        demand.setdefault((dc, p), 0)

# Production capacities
prod_capacity = {(plant, p): 100 if plant == 'Plant1' else 80
                 for plant in plants for p in products}

# Processing time (hrs/unit)
prod_time_per_unit = {(plant, p): 0.5 + 0.05 * i
                      for i, p in enumerate(products) for plant in plants}

# Transit times & costs
transit_time = {(plant, dc): 5 + (i + j) % 4
                for i, plant in enumerate(plants)
                for j, dc in enumerate(dcs)}

trans_cost_per_unit = {(plant, dc): 2 + ((i + j) % 3)
                       for i, plant in enumerate(plants)
                       for j, dc in enumerate(dcs)}

# Buffer capacity
buffer_capacity = {p: 50 for p in products}

# Limits
max_batches = 10
trans_batches = 10
H = 1e5

# ---- MODEL ----
prob = pulp.LpProblem("Multifactory_Networked_Scheduling", pulp.LpMinimize)

# ---- VARIABLES ----
prod_qty = pulp.LpVariable.dicts("prod_qty",
    ((plant, p, b) for plant in plants for p in products for b in range(max_batches)), lowBound=0)
prod_start = pulp.LpVariable.dicts("prod_start",
    ((plant, p, b) for plant in plants for p in products for b in range(max_batches)), lowBound=0)

trans_qty = pulp.LpVariable.dicts("trans_qty",
    ((plant, dc, p, b) for plant in plants for dc in dcs for p in products for b in range(trans_batches)), lowBound=0)
trans_start = pulp.LpVariable.dicts("trans_start",
    ((plant, dc, p, b) for plant in plants for dc in dcs for p in products for b in range(trans_batches)), lowBound=0)

# Binary link: 1 if trans batch b from plant->dc->product happens after prod batch pb
link_bin = pulp.LpVariable.dicts("link_bin",
    ((plant, dc, p, b, pb) for plant in plants for dc in dcs for p in products for b in range(trans_batches) for pb in range(max_batches)),
    cat="Binary")

buffer_lvl = pulp.LpVariable.dicts("buffer_lvl", ((dc, p) for dc in dcs for p in products), lowBound=0)

makespan = pulp.LpVariable("makespan", lowBound=0)

# ----- OBJECTIVE -----
prod_cost_per_unit = 10
alpha_cost = 1.0
beta_time = 5.0
total_prod_cost = pulp.lpSum(prod_qty[plant, p, b] * prod_cost_per_unit
                             for plant in plants for p in products for b in range(max_batches))

total_trans_cost = pulp.lpSum(trans_qty[plant, dc, p, b] * trans_cost_per_unit[(plant, dc)]
                              for plant in plants for dc in dcs for p in products for b in range(trans_batches))

prob += alpha_cost * (total_prod_cost + total_trans_cost) + beta_time * makespan

# ----- CONSTRAINTS -----
# Demand
for dc in dcs:
    for p in products:
        prob += pulp.lpSum(trans_qty[plant, dc, p, b]
                           for plant in plants for b in range(trans_batches)) >= demand[(dc, p)]

# Capacity
for plant in plants:
    for p in products:
        for b in range(max_batches - 1):
            prob += prod_qty[(plant, p, b)] <= prod_capacity[(plant, p)]

# Production sequencing
for plant in plants:
    for p in products:
        for b in range(max_batches - 1):
            proc_time = prod_time_per_unit[(plant, p)]
            prob += prod_start[(plant, p, b+1)] >= prod_start[(plant, p, b)] + proc_time * prod_qty[(plant, p, b)]

# Transport only after production using Big-M and binary link
for plant in plants:
    for dc in dcs:
        for p in products:
            for b in range(trans_batches):
                for pb in range(max_batches):
                    proc_time = prod_time_per_unit[(plant, p)]
                    # If link_bin = 1, transport starts after production ends
                    prob += trans_start[(plant, dc, p, b)] >= prod_start[(plant, p, pb)]
                    # Linking quantity to binary 
                    prob += trans_qty[(plant, dc, p, b)] <= H * link_bin[(plant, dc, p, b, pb)]

# Transit time <= makespan
for plant in plants:
    for dc in dcs:
        for p in products:
            for b in range(trans_batches):
                prob += trans_start[(plant, dc, p, b)] + transit_time[(plant, dc)] <= makespan

# Buffer
for dc in dcs:
    for p in products:
        arrival = pulp.lpSum(trans_qty[plant, dc, p, b] for plant in plants for b in range(trans_batches))
        prob += buffer_lvl[(dc, p)] == arrival - demand[(dc, p)]
        prob += buffer_lvl[(dc, p)] <= buffer_capacity[p]
        prob += buffer_lvl[(dc, p)] >= 0

# ---- SOLVE ----
solver = pulp.PULP_CBC_CMD(msg=True)
prob.solve(solver)

# ---- RESULTS ----
print(f"\nStatus: {pulp.LpStatus[prob.status]}")
if pulp.LpStatus[prob.status] == "Optimal":
    print(f"Total cost + makespan objective: {pulp.value(prob.objective):.2f}")
    print(f"Total schedule makespan: {pulp.value(makespan):.2f} hours")

    print("\nProduction Schedule: ")
    for plant in plants:
        for p in products:
            for b in range(max_batches):
                qty = pulp.value(prod_qty[(plant, p, b)])
                if qty and qty > 0.1:
                    print(f"  {plant} | {p:<7} | Batch {b} | Qty: {qty:.1f} | Start: {pulp.value(prod_start[(plant, p, b)]):.2f}")
    
    print("\nTransportation Schedule: ")
    for plant in plants:
        for p in products:
            for b in range(trans_batches):
                qty = pulp.value(trans_qty[(plant, dc, p, b)])
                if qty and qty > 0.1:
                    print(f"  {plant} -> {dc} | {p:<7} | Batch {b} | Qty: {qty:.1f} | Start: {pulp.value(trans_start[(plant, dc, p, b)]):.2f}")

else:
    print("No optimal solution found.")
