# Kaiju Architecture

Kaiju is a Large Computational Engineering Model (LCEM) workspace composed of four active layers:

1. Geometry runtime: .NET 8 server in `kaiju/core/engine/` hosting gRPC on `localhost:5050` and mesh preview HTTP on `localhost:5052`.
2. Computational kernels: PicoGK voxel wrappers in `kaiju/core/kernel/`, ShapeKernel code in `kaiju/reference_libraries/GeoShape/`, and CEM modules in `kaiju/cem_library/`.
3. AI backbone: Python orchestrator in `kaiju/ai_bridge/ai_orchestrator.py`, with Caspian subsystems exposed through WebSocket on `ws://localhost:5051/ai` and auth/config REST on `localhost:5053`.
4. GUI: Vite + Three.js workspace in `kaiju/gui/`, routed through `src/main.js` and rendered by `src/app.js`.

## Runtime Flow

The GUI sends WebSocket messages to the AI orchestrator. Geometry commands are normalized through DIIR or direct command payloads and forwarded to the C# GeometryServer. Mesh previews flow back through REST/WebSocket mesh streaming and are rendered by the Three.js viewport.

Simulation and manufacturing requests are handled by `kaiju/ai_bridge/simulation_runner.py`, which calls:

- `simulation/calculix_bridge.py` for structural, modal, coupled, and transient dynamics.
- `simulation/su2_bridge.py` for CFD and CHT.
- `simulation/topology_optimizer.py` for SIMP density optimization.
- `manufacturing/toolpath_generator.py` for G-Code/toolpath estimates.
- `simulation/kinematics_bridge.py` for kinematic assembly foundations.

## Service Ports

- `3000`: Vite GUI.
- `5050`: Geometry gRPC.
- `5051`: AI WebSocket bridge.
- `5052`: Mesh preview HTTP.
- `5053`: Auth/config REST.

## Hardening Notes

`start-kaiju.ps1` starts services in the background, writes logs to `kaiju/logs/`, supports `-SkipGui`, `-SkipAgent`, and `-SkipGeometry`, and performs retrying health checks before reporting readiness.
