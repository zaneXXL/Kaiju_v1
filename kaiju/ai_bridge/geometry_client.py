from __future__ import annotations

import json
import os
from pathlib import Path
import sys
from typing import Any

import grpc

_AI_BRIDGE_DIR = Path(__file__).resolve().parent
_GENERATED_DIR = _AI_BRIDGE_DIR / "generated"
if str(_GENERATED_DIR) not in sys.path:
    sys.path.insert(0, str(_GENERATED_DIR))

import kaiju_pb2
import kaiju_pb2_grpc


def _positive_int_env(name: str, fallback: int) -> int:
    try:
        value = int(os.getenv(name, str(fallback)))
    except (TypeError, ValueError):
        return fallback
    return value if value > 0 else fallback


GRPC_MESSAGE_LIMIT_BYTES = _positive_int_env("KAIJU_GRPC_MESSAGE_LIMIT_BYTES", 512 * 1024 * 1024)


class GeometryGrpcClient:
    def __init__(self, host: str = "localhost", port: int = 5050) -> None:
        self._target = f"{host}:{port}"
        self._channel: grpc.aio.Channel | None = None
        self._stub: Any = None
        self._channel_options = [
            ("grpc.max_receive_message_length", GRPC_MESSAGE_LIMIT_BYTES),
            ("grpc.max_send_message_length", GRPC_MESSAGE_LIMIT_BYTES),
        ]

    async def __aenter__(self) -> "GeometryGrpcClient":
        if self._stub is None:
            self._channel = grpc.aio.insecure_channel(self._target, options=self._channel_options)
            self._stub = kaiju_pb2_grpc.KaijuGeometryStub(self._channel)
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close()

    async def close(self) -> None:
        if self._channel is not None:
            await self._channel.close()
        self._channel = None
        self._stub = None

    async def get_properties(self, shape_id: str, timeout: float = 20.0):
        if self._stub is None:
            await self.__aenter__()
        return await self._stub.GetProperties(
            kaiju_pb2.ShapeIdRequest(shape_id=shape_id),
            timeout=timeout,
        )

    async def create_sphere(
        self,
        radius_mm: float,
        center: tuple[float, float, float] = (0.0, 0.0, 0.0),
        label: str = "",
        timeout: float = 20.0,
    ):
        if self._stub is None:
            await self.__aenter__()
        return await self._stub.CreateSphere(
            kaiju_pb2.CreateSphereRequest(
                center=kaiju_pb2.Vector3(x=center[0], y=center[1], z=center[2]),
                radius_mm=radius_mm,
                label=label,
            ),
            timeout=timeout,
        )

    async def create_box(
        self,
        length_mm: float,
        width_mm: float,
        depth_mm: float,
        center: tuple[float, float, float] = (0.0, 0.0, 0.0),
        label: str = "",
        timeout: float = 20.0,
    ):
        if self._stub is None:
            await self.__aenter__()
        return await self._stub.CreateBox(
            kaiju_pb2.CreateBoxRequest(
                center=kaiju_pb2.Vector3(x=center[0], y=center[1], z=center[2]),
                length_mm=length_mm,
                width_mm=width_mm,
                depth_mm=depth_mm,
                label=label,
            ),
            timeout=timeout,
        )

    async def create_cylinder(
        self,
        radius_mm: float,
        length_mm: float,
        center: tuple[float, float, float] = (0.0, 0.0, 0.0),
        label: str = "",
        timeout: float = 20.0,
    ):
        if self._stub is None:
            await self.__aenter__()
        return await self._stub.CreateCylinder(
            kaiju_pb2.CreateCylinderRequest(
                center=kaiju_pb2.Vector3(x=center[0], y=center[1], z=center[2]),
                radius_mm=radius_mm,
                length_mm=length_mm,
                label=label,
            ),
            timeout=timeout,
        )

    async def import_mesh(
        self,
        path: str,
        format: str = "stl",
        scale_factor: float = 1.0,
        center_on_origin: bool = True,
        translation_mm: tuple[float, float, float] = (0.0, 0.0, 0.0),
        smoothen_mm: float = 0.0,
        label: str = "",
        timeout: float = 45.0,
    ):
        if self._stub is None:
            await self.__aenter__()
        return await self._stub.ImportMesh(
            kaiju_pb2.ImportMeshRequest(
                path=path,
                format=format,
                scale_factor=scale_factor,
                center_on_origin=center_on_origin,
                translation_mm=kaiju_pb2.Vector3(
                    x=translation_mm[0],
                    y=translation_mm[1],
                    z=translation_mm[2],
                ),
                smoothen_mm=smoothen_mm,
                label=label,
            ),
            timeout=timeout,
        )

    async def bool_union(
        self,
        shape_a_id: str,
        shape_b_id: str,
        label: str = "",
        timeout: float = 20.0,
    ):
        if self._stub is None:
            await self.__aenter__()
        return await self._stub.BoolUnion(
            kaiju_pb2.BoolOperationRequest(
                shape_a_id=shape_a_id,
                shape_b_id=shape_b_id,
                label=label,
            ),
            timeout=timeout,
        )

    async def bool_subtract(
        self,
        shape_a_id: str,
        shape_b_id: str,
        label: str = "",
        timeout: float = 20.0,
    ):
        if self._stub is None:
            await self.__aenter__()
        return await self._stub.BoolSubtract(
            kaiju_pb2.BoolOperationRequest(
                shape_a_id=shape_a_id,
                shape_b_id=shape_b_id,
                label=label,
            ),
            timeout=timeout,
        )

    async def bool_intersect(
        self,
        shape_a_id: str,
        shape_b_id: str,
        label: str = "",
        timeout: float = 20.0,
    ):
        if self._stub is None:
            await self.__aenter__()
        return await self._stub.BoolIntersect(
            kaiju_pb2.BoolOperationRequest(
                shape_a_id=shape_a_id,
                shape_b_id=shape_b_id,
                label=label,
            ),
            timeout=timeout,
        )

    async def offset(self, shape_id: str, distance_mm: float, label: str = "", timeout: float = 20.0):
        if self._stub is None:
            await self.__aenter__()
        return await self._stub.Offset(
            kaiju_pb2.OffsetRequest(
                shape_id=shape_id,
                distance_mm=distance_mm,
                label=label,
            ),
            timeout=timeout,
        )

    async def shell(
        self,
        shape_id: str,
        thickness_mm: float,
        inner_offset_mm: float = 0.0,
        outer_offset_mm: float = 0.0,
        smooth_inner_mm: float = 0.0,
        label: str = "",
        timeout: float = 20.0,
    ):
        if self._stub is None:
            await self.__aenter__()
        return await self._stub.Shell(
            kaiju_pb2.ShellRequest(
                shape_id=shape_id,
                thickness_mm=thickness_mm,
                inner_offset_mm=inner_offset_mm,
                outer_offset_mm=outer_offset_mm,
                smooth_inner_mm=smooth_inner_mm,
                label=label,
            ),
            timeout=timeout,
        )

    async def fillet(self, shape_id: str, radius_mm: float, label: str = "", timeout: float = 20.0):
        if self._stub is None:
            await self.__aenter__()
        return await self._stub.Fillet(
            kaiju_pb2.FilletRequest(
                shape_id=shape_id,
                radius_mm=radius_mm,
                label=label,
            ),
            timeout=timeout,
        )

    async def smoothen(self, shape_id: str, distance_mm: float, label: str = "", timeout: float = 20.0):
        if self._stub is None:
            await self.__aenter__()
        return await self._stub.Smoothen(
            kaiju_pb2.SmoothenRequest(
                shape_id=shape_id,
                distance_mm=distance_mm,
                label=label,
            ),
            timeout=timeout,
        )

    async def render_implicit(
        self,
        kind: str,
        bounds: dict[str, Any],
        *,
        label: str = "",
        unit_size_mm: float = 12.0,
        wall_thickness_mm: float = 2.0,
        radius_mm: float = 10.0,
        center: tuple[float, float, float] = (0.0, 0.0, 0.0),
        axis_mm: tuple[float, float, float] = (10.0, 10.0, 10.0),
        epsilon_1: float = 1.0,
        epsilon_2: float = 1.0,
        iso_level: float = 0.0,
        solid: bool = False,
        min_unit_size_mm: float = 0.0,
        max_unit_size_mm: float = 0.0,
        variable_cell_mode: str = "none",
        timeout: float = 45.0,
    ):
        if self._stub is None:
            await self.__aenter__()

        request = kaiju_pb2.ImplicitRenderRequest(
            implicit=kaiju_pb2.ImplicitSpec(
                kind=_implicit_kind_value(kind),
                unit_size_mm=unit_size_mm,
                wall_thickness_mm=wall_thickness_mm,
                radius_mm=radius_mm,
                center=_vector3_proto(center),
                axis_x_mm=axis_mm[0],
                axis_y_mm=axis_mm[1],
                axis_z_mm=axis_mm[2],
                epsilon_1=epsilon_1,
                epsilon_2=epsilon_2,
                iso_level=iso_level,
                solid=solid,
                min_unit_size_mm=min_unit_size_mm,
                max_unit_size_mm=max_unit_size_mm,
                variable_cell_mode=_variable_cell_mode_value(variable_cell_mode),
            ),
            bounds=_bounds_proto(bounds),
            label=label,
        )
        return await self._stub.RenderImplicit(request, timeout=timeout)

    async def intersect_implicit(
        self,
        shape_id: str,
        kind: str,
        *,
        label: str = "",
        unit_size_mm: float = 12.0,
        wall_thickness_mm: float = 2.0,
        radius_mm: float = 10.0,
        center: tuple[float, float, float] = (0.0, 0.0, 0.0),
        axis_mm: tuple[float, float, float] = (10.0, 10.0, 10.0),
        epsilon_1: float = 1.0,
        epsilon_2: float = 1.0,
        iso_level: float = 0.0,
        solid: bool = False,
        min_unit_size_mm: float = 0.0,
        max_unit_size_mm: float = 0.0,
        variable_cell_mode: str = "none",
        timeout: float = 45.0,
    ):
        if self._stub is None:
            await self.__aenter__()

        request = kaiju_pb2.ImplicitIntersectionRequest(
            shape_id=shape_id,
            implicit=kaiju_pb2.ImplicitSpec(
                kind=_implicit_kind_value(kind),
                unit_size_mm=unit_size_mm,
                wall_thickness_mm=wall_thickness_mm,
                radius_mm=radius_mm,
                center=_vector3_proto(center),
                axis_x_mm=axis_mm[0],
                axis_y_mm=axis_mm[1],
                axis_z_mm=axis_mm[2],
                epsilon_1=epsilon_1,
                epsilon_2=epsilon_2,
                iso_level=iso_level,
                solid=solid,
                min_unit_size_mm=min_unit_size_mm,
                max_unit_size_mm=max_unit_size_mm,
                variable_cell_mode=_variable_cell_mode_value(variable_cell_mode),
            ),
            label=label,
        )
        return await self._stub.IntersectImplicit(request, timeout=timeout)

    async def create_gyroid(
        self,
        cell_size_mm: float,
        wall_thickness_mm: float,
        bounding_radius_mm: float = 0.0,
        box_size_mm: float = 0.0,
        bounds: dict[str, Any] | None = None,
        reference_shape_id: str = "",
        center: tuple[float, float, float] = (0.0, 0.0, 0.0),
        label: str = "",
        timeout: float = 30.0,
    ):
        if self._stub is None:
            await self.__aenter__()

        request = kaiju_pb2.CreateGyroidRequest(
            cell_size_mm=cell_size_mm,
            wall_thickness_mm=wall_thickness_mm,
            bounding_radius_mm=bounding_radius_mm,
            box_size_mm=box_size_mm,
            reference_shape_id=reference_shape_id,
            center=kaiju_pb2.Vector3(x=center[0], y=center[1], z=center[2]),
            label=label,
        )

        if isinstance(bounds, dict):
            min_point = bounds.get("min", {}) if isinstance(bounds.get("min", {}), dict) else {}
            max_point = bounds.get("max", {}) if isinstance(bounds.get("max", {}), dict) else {}
            request.bounds.min.x = float(min_point.get("x", 0.0) or 0.0)
            request.bounds.min.y = float(min_point.get("y", 0.0) or 0.0)
            request.bounds.min.z = float(min_point.get("z", 0.0) or 0.0)
            request.bounds.max.x = float(max_point.get("x", 0.0) or 0.0)
            request.bounds.max.y = float(max_point.get("y", 0.0) or 0.0)
            request.bounds.max.z = float(max_point.get("z", 0.0) or 0.0)

        return await self._stub.CreateGyroid(
            request,
            timeout=timeout,
        )

    async def export_stl(self, shape_id: str, path: str, timeout: float = 20.0):
        if self._stub is None:
            await self.__aenter__()
        return await self._stub.ExportSTL(
            kaiju_pb2.ExportRequest(shape_id=shape_id, path=path),
            timeout=timeout,
        )

    async def export_openvdb(self, shape_id: str, path: str, timeout: float = 20.0):
        if self._stub is None:
            await self.__aenter__()
        return await self._stub.ExportOpenVDB(
            kaiju_pb2.ExportRequest(shape_id=shape_id, path=path),
            timeout=timeout,
        )

    async def execute_command_sequence(self, commands: list[dict[str, Any]], timeout: float = 60.0):
        if self._stub is None:
            await self.__aenter__()

        proto_commands = []
        for command in commands:
            command_type = str(command.get("type", "") or "")
            params = command.get("params", {})
            if not isinstance(params, dict):
                params = {}
            proto_commands.append(
                kaiju_pb2.Command(
                    type=command_type,
                    params_json=json.dumps(params),
                )
            )

        return await self._stub.ExecuteCommandSequence(
            kaiju_pb2.ExecuteCommandSequenceRequest(commands=proto_commands),
            timeout=timeout,
        )

    async def ray_cast(
        self,
        shape_id: str,
        origin: tuple[float, float, float],
        direction: tuple[float, float, float],
        timeout: float = 20.0,
    ):
        if self._stub is None:
            await self.__aenter__()
        return await self._stub.RayCast(
            kaiju_pb2.RayCastRequest(
                shape_id=shape_id,
                origin=kaiju_pb2.Vector3(x=origin[0], y=origin[1], z=origin[2]),
                direction=kaiju_pb2.Vector3(x=direction[0], y=direction[1], z=direction[2]),
            ),
            timeout=timeout,
        )


def _vector3_proto(values: tuple[float, float, float]):
    return kaiju_pb2.Vector3(x=float(values[0]), y=float(values[1]), z=float(values[2]))


def _bounds_proto(bounds: dict[str, Any]):
    min_point = bounds.get("min", {}) if isinstance(bounds.get("min", {}), dict) else {}
    max_point = bounds.get("max", {}) if isinstance(bounds.get("max", {}), dict) else {}
    return kaiju_pb2.Bounds(
        min=kaiju_pb2.Vector3(
            x=float(min_point.get("x", 0.0) or 0.0),
            y=float(min_point.get("y", 0.0) or 0.0),
            z=float(min_point.get("z", 0.0) or 0.0),
        ),
        max=kaiju_pb2.Vector3(
            x=float(max_point.get("x", 0.0) or 0.0),
            y=float(max_point.get("y", 0.0) or 0.0),
            z=float(max_point.get("z", 0.0) or 0.0),
        ),
    )


def _implicit_kind_value(kind: str):
    mapping = {
        "gyroid": kaiju_pb2.IMPLICIT_KIND_GYROID,
        "sphere": kaiju_pb2.IMPLICIT_KIND_SPHERE,
        "super_ellipsoid": kaiju_pb2.IMPLICIT_KIND_SUPER_ELLIPSOID,
        "superellipsoid": kaiju_pb2.IMPLICIT_KIND_SUPER_ELLIPSOID,
        "schwarz_p": kaiju_pb2.IMPLICIT_KIND_SCHWARZ_P,
        "schwartz": kaiju_pb2.IMPLICIT_KIND_SCHWARZ_P,
        "schwartz_p": kaiju_pb2.IMPLICIT_KIND_SCHWARZ_P,
        "schwarz_d": kaiju_pb2.IMPLICIT_KIND_SCHWARZ_D,
        "schwartz_d": kaiju_pb2.IMPLICIT_KIND_SCHWARZ_D,
        "diamond": kaiju_pb2.IMPLICIT_KIND_DIAMOND,
        "lidinoid": kaiju_pb2.IMPLICIT_KIND_LIDINOID,
        "neovius": kaiju_pb2.IMPLICIT_KIND_NEOVIUS,
        "iwp": kaiju_pb2.IMPLICIT_KIND_IWP,
        "frd": kaiju_pb2.IMPLICIT_KIND_FRD,
    }
    return mapping.get(kind.strip().lower(), kaiju_pb2.IMPLICIT_KIND_GYROID)


def _variable_cell_mode_value(mode: str):
    mapping = {
        "none": kaiju_pb2.VARIABLE_CELL_MODE_NONE,
        "axial_x": kaiju_pb2.VARIABLE_CELL_MODE_AXIAL_X,
        "axial_y": kaiju_pb2.VARIABLE_CELL_MODE_AXIAL_Y,
        "axial_z": kaiju_pb2.VARIABLE_CELL_MODE_AXIAL_Z,
        "radial": kaiju_pb2.VARIABLE_CELL_MODE_RADIAL,
    }
    return mapping.get(mode.strip().lower(), kaiju_pb2.VARIABLE_CELL_MODE_NONE)
