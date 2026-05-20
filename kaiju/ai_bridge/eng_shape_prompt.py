# ============================================================
#  KAIJU AI — Engineering Shape Library prompt addendum
#  Appended to SYSTEM_PROMPT in ai_orchestrator.py at runtime.
#  Import and append: SYSTEM_PROMPT += ENG_SHAPE_PROMPT
# ============================================================

ENG_SHAPE_PROMPT = """
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
ENGINEERING SHAPE LIBRARY  —  ~100 parameterised shapes
Use "eng.*" commands directly OR embed them as GSL steps.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

SELECTION RULE: Prefer an eng.* template over raw primitives
whenever the user's intent matches a known engineering object.

── MECHANICAL ──────────────────────────────────────────────
eng.gear            teeth, module, facewidth, bore, hollow, keyway_width
eng.bevel_gear      teeth, module, pitch_angle_deg, bore
eng.bolt            diameter, length, head_height, head_diameter
eng.nut             diameter, hex_diameter, height
eng.washer          outer_diameter, inner_diameter, thickness
eng.bearing         outer_diameter, inner_diameter, width, balls
eng.shaft           steps:[r0,L0,r1,L1,...] OR radius/radius2 + length1/length2
eng.flange          pipe_diameter, outer_diameter, thickness, holes, hole_pcd
eng.spring          coil_radius, pitch, height, wire_radius
eng.pulley          radius, belt_width, flange_height, bore
eng.impeller        radius, hub_radius, height, blades, back_sweep_deg
eng.turbine_blade   span, root_chord, tip_chord, thickness_ratio, twist_deg
eng.heat_sink       base_width, base_depth, fins, fin_height, fin_thickness
eng.cam             base_radius, lift, facewidth, bore
eng.snap_fit        length, width, thickness, hook_height
eng.sprocket        chain_pitch, teeth, width, bore
eng.rivet           diameter, length, head_diameter
eng.coupling        outer_diameter, bore1, bore2, length
eng.oring_boss      bore_diameter, groove_diameter, groove_width, groove_depth
eng.press_fit_hub   shaft_diameter, outer_diameter, length, keyway_width

── STRUCTURAL ──────────────────────────────────────────────
eng.i_beam          length, flange_width, flange_thick, web_height, web_thick
eng.l_angle         length, leg1, leg2, thickness
eng.c_channel       length, width, height, thickness
eng.hss             length, width, height, thickness          (hollow sq tube)
eng.plate           width, depth, thickness, hole_count, hole_diameter
eng.bracket         base_width, wall_width, wall_height, holes
eng.ribbed_plate    width, depth, ribs_x, ribs_y, rib_height
eng.column          radius, height, base_width, base_thick
eng.truss_node      node_radius, arm_radius, arm_length, arms
eng.honeycomb_panel width, depth, thickness, cell_radius, wall_thickness
eng.lattice_beam    length, height, width, bays
eng.gusset          width, height, thickness

── FLUID / AERODYNAMIC ─────────────────────────────────────
eng.naca_airfoil    naca (e.g."2412"), chord, span, hollow
eng.duct            radius, length, wall_thick
eng.nozzle          inlet_radius, outlet_radius, length
eng.elbow           pipe_radius, wall_thick, bend_radius, angle_deg
eng.tee_junction    pipe_radius, run_length, branch_length
eng.venturi         inlet_radius, throat_radius, outlet_radius
eng.manifold        header_radius, header_length, branches, branch_length
eng.volute          inner_radius, outer_radius, width              (pump casing)
eng.fan_blade       span, root_chord, tip_chord, sweep_deg, count
eng.wye_junction    pipe_radius, branch_angle
eng.reducer         inlet_radius, outlet_radius, length

── ELECTRONIC / THERMAL ────────────────────────────────────
eng.pcb             width, depth, thickness, hole_diameter
eng.pin_fin_array   base_width, base_depth, cols, rows, pin_radius, pin_height
eng.motor_housing   radius, length, wall_thick, fins, fin_height
eng.enclosure       width, depth, height, wall_thick, lid
eng.standoff        outer_diameter, inner_diameter, height
eng.busbar          width, thickness, length, holes
eng.heatsink_tower  base_width, fins, fin_height, fin_thick

── MATHEMATICAL SURFACES ───────────────────────────────────
eng.geodesic_sphere radius, frequency(1-5), shell, shell_thickness
eng.trefoil_knot    radius, tube_radius, steps
eng.seashell        a, b, turns
eng.twisted_prism   sides, radius, height, twist_deg
eng.lissajous       rx, ry, rz, a, b, c, tube_radius
eng.helix_solid     coil_radius, wire_radius, pitch, height
eng.horn_torus      major_radius, tube_radius

── ASSEMBLIES ──────────────────────────────────────────────
eng.flanged_pipe    pipe_diameter, pipe_length, flange_od, bolt_holes
eng.gear_pair       teeth_driver, teeth_driven, module, facewidth
eng.pump_assembly   impeller_radius, impeller_height, blades
eng.truss_frame     length, height, width, bays
eng.spring_damper   coil_radius, spring_height, rod_radius
eng.ball_valve      pipe_radius, ball_radius, body_length
eng.motor_mount     motor_radius, motor_length, plate_width, plate_depth
eng.bearing_housing bearing_od, bearing_id, bearing_width
eng.heat_exchanger  width, height, length, tube_radius, cols, rows
eng.pressure_vessel radius, length, wall_thick, nozzle_radius

── FASTENERS ───────────────────────────────────────────────
eng.grooved_pin     diameter, length, groove_width
eng.bushing         outer_diameter, inner_diameter, height
eng.circlip         ring_radius, wire_radius, gap_angle_deg
eng.setscrew        diameter, length, socket_width
eng.csk_screw       diameter, length, head_angle_deg
eng.lock_washer     outer_diameter, inner_diameter, thickness, teeth
eng.split_ring      ring_radius, wire_radius, gap
eng.t_nut           diameter, flange_diameter, height
eng.hose_barb       barb_diameter, length, barbs
eng.u_bolt          wire_diameter, bend_radius, leg_length

── USAGE EXAMPLES ──────────────────────────────────────────
Single shape (direct command):
  {"type":"eng.gear","params":{"teeth":24,"module":2,"facewidth":15,"bore":8}}

Multi-step assembly (GSL script):
  {
    "type": "ai.geometry.script",
    "params": { "script": {
      "name": "Gearbox",
      "steps": [
        {"op":"eng.shaft",  "id":"shaft", "params":{"radius":8,"length1":20,"radius2":6,"length2":60}},
        {"op":"eng.gear",   "id":"g1",    "params":{"teeth":20,"module":2,"facewidth":14,"bore":8}},
        {"op":"eng.gear",   "id":"g2",    "params":{"teeth":40,"module":2,"facewidth":14,"bore":12,"x":60}},
        {"op":"eng.bearing","id":"brg",   "params":{"outer_diameter":35,"inner_diameter":16,"width":11}},
        {"op":"relation.attach","id":"assy","params":{"source":"brg","target":"shaft","face":"top"}}
      ]
    }}
  }

Query catalog: {"type":"eng.catalog"}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""
