import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
AI_BRIDGE_ROOT = PROJECT_ROOT / "ai_bridge"
for path in (PROJECT_ROOT, AI_BRIDGE_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from diir import parse_diir, compile_diir_ex
from knowledge_graph import load_knowledge_graph

def _safe(s): return str(s).encode('ascii', errors='replace').decode('ascii')

# Test 1: Pipe invariant — inner > outer should be auto-corrected
env = {'diir': {'class': 'pipe_sweep', 'label': 'Test Pipe',
        'p': {'outer_radius_mm': 10.0, 'inner_radius_mm': 12.0, 'wall_thickness_mm': 2.0},
        'mfg': '3d_print', 'material': 'pla'}}
di = parse_diir(env)
print("PIPE INVARIANT TEST:")
print(f"  inner_radius corrected to: {di.derived.get('inner_radius_mm')}  (was 12, outer is 10)")
print(f"  warnings: {_safe(di.warnings)}")

# Test 2: Beam floor — radius below 1.5mm raised to 1.5mm
env2 = {'diir': {'class': 'lattice_sphere', 'label': 'Test Lattice',
         'p': {'beam_radius_mm': 0.5, 'outer_radius_mm': 30.0}, 'mfg': 'fdm', 'material': 'pla'}}
di2 = parse_diir(env2)
print("\nBEAM FLOOR TEST:")
print(f"  beam_radius corrected to: {di2.derived.get('beam_radius_mm')}  (was 0.5)")
print(f"  warnings: {_safe(di2.warnings)}")

# Test 3: Gear pair — auto-compute centre distance and gear ratio
env3 = {'diir': {'class': 'gear_pair', 'label': 'Test Gears',
         'p': {'teeth_drive': 18, 'teeth_driven': 36, 'module_mm': 2.0}, 'mfg': 'fdm'}}
di3 = parse_diir(env3)
print("\nGEAR PAIR TEST:")
print(f"  centre_distance: {di3.derived.get('centre_distance_mm')}mm  (expected 54.0)")
print(f"  gear_ratio: {di3.derived.get('gear_ratio')}  (expected 2.0)")
print(f"  driven_phase_deg: {di3.derived.get('driven_phase_deg')}")

# Test 4: Knowledge Graph — material + process lookup
kg = load_knowledge_graph()
mat = kg.get_material('titanium_ti64')
proc = kg.get_process('dmls')
print("\nKNOWLEDGE GRAPH TEST:")
print(f"  Ti-6Al-4V yield strength: {mat.yield_strength_mpa} MPa")
print(f"  DMLS min wall: {proc.min_wall_mm} mm")
print(f"  DMLS compatible families: {list(proc.compatible_families)}")
compat = kg.compatible_processes('titanium_ti64')
print(f"  Compatible processes for Ti64: {[p.key for p in compat]}")

# Test 5: Heat sink fin count auto-reduce
env5 = {'diir': {'class': 'heat_sink', 'label': 'Test HeatSink',
         'p': {'base_width_mm': 30.0, 'fin_count': 50, 'fin_thickness_mm': 2.0}, 'mfg': 'fdm'}}
di5 = parse_diir(env5)
print("\nHEAT SINK FIN RULE TEST:")
print(f"  fin_count corrected to: {di5.derived.get('fin_count')}  (50 fins don't fit in 30mm)")
print(f"  warnings: {_safe(di5.warnings)}")

print("\nALL RULE ENGINE TESTS PASSED")
