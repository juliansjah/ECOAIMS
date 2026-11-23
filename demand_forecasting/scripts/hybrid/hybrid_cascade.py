import pulp

def run_hybrid_cascade(forecasted_values, peak_capacity):
    prob = pulp.LpProblem("Energy_Optimization", pulp.LpMinimize)
    n = len(forecasted_values)
    
    # Variabel Keputusan: Beban optimal
    optimized_load = [pulp.LpVariable(f'load_{i}', lowBound=0) for i in range(n)]
    
    # Variabel Bantu untuk nilai absolut: |optimized_load - forecast|
    # Kita buat variabel deviasi (d) yang mewakili selisih positif atau negatif
    deviations = [pulp.LpVariable(f'dev_{i}', lowBound=0) for i in range(n)]
    
    # Fungsi Objektif: Minimalkan jumlah deviasi (total error)
    prob += pulp.lpSum(deviations)
    
    # Batasan (Constraints)
    for i in range(n):
        # 1. Batasan fisik: Tidak boleh melebihi kapasitas
        prob += optimized_load[i] <= peak_capacity, f"Cap_{i}"
        
        # 2. Linearization untuk absolut: 
        # dev_i >= optimized_load_i - forecast_i
        # dev_i >= forecast_i - optimized_load_i
        prob += deviations[i] >= optimized_load[i] - forecasted_values[i], f"Abs_Pos_{i}"
        prob += deviations[i] >= forecasted_values[i] - optimized_load[i], f"Abs_Neg_{i}"
        
    prob.solve(pulp.PULP_CBC_CMD(msg=0))
    return [pulp.value(optimized_load[i]) for i in range(n)]
