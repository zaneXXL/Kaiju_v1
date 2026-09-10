using System.Globalization;
using System.Text.Json;
using System.Text.Json.Nodes;
using Kaiju.Proto;
using PicoGK;
using NumericVector3 = System.Numerics.Vector3;

namespace Kaiju.Server;

public sealed class CommandDispatcher
{
    private readonly GeometryStore _store;
    private readonly ILogger<CommandDispatcher> _logger;

    public CommandDispatcher(GeometryStore store, ILogger<CommandDispatcher> logger)
    {
        _store = store;
        _logger = logger;
    }

    public async Task<ExecuteCommandSequenceReply> ExecuteAsync(IEnumerable<Command> commands, CancellationToken cancellationToken = default)
    {
        var reply = new ExecuteCommandSequenceReply { Success = true };
        var producedShapeIds = new List<string>();
        ShapeSnapshot? lastShape = null;
        var currentShapeId = string.Empty;
        var stepIndex = 0;

        try
        {
            foreach (var command in commands)
            {
                cancellationToken.ThrowIfCancellationRequested();
                stepIndex++;

                if (string.IsNullOrWhiteSpace(command.Type))
                {
                    throw new InvalidOperationException($"Command {stepIndex} is missing a type.");
                }

                var resolvedParams = ResolvePlaceholders(ParseParams(command.ParamsJson), producedShapeIds);
                var stepResult = new CommandStepResult
                {
                    Step = stepIndex,
                    CommandType = command.Type,
                    ResolvedParamsJson = resolvedParams.ToJsonString(),
                };

                switch (command.Type)
                {
                    case "shape.sphere":
                    {
                        var shape = await _store.CreateSphereAsync(
                            GetCenter(resolvedParams),
                            GetFloat(resolvedParams, "radius_mm", 25f),
                            GetString(resolvedParams, "label"),
                            cancellationToken);
                        stepResult.Shape = shape.ToProto();
                        producedShapeIds.Add(shape.ShapeId);
                        lastShape = shape;
                        currentShapeId = shape.ShapeId;
                        break;
                    }
                    case "shape.box":
                    {
                        var shape = await _store.CreateBoxAsync(
                            GetCenter(resolvedParams),
                            GetFloat(resolvedParams, "length_mm", 30f),
                            GetFloat(resolvedParams, "width_mm", 30f),
                            GetFloat(resolvedParams, "depth_mm", 30f),
                            GetString(resolvedParams, "label"),
                            cancellationToken);
                        stepResult.Shape = shape.ToProto();
                        producedShapeIds.Add(shape.ShapeId);
                        lastShape = shape;
                        currentShapeId = shape.ShapeId;
                        break;
                    }
                    case "shape.cylinder":
                    {
                        var shape = await _store.CreateCylinderAsync(
                            GetCenter(resolvedParams),
                            GetFloat(resolvedParams, "radius_mm", 15f),
                            GetFloat(resolvedParams, "length_mm", 50f),
                            GetString(resolvedParams, "label"),
                            cancellationToken);
                        stepResult.Shape = shape.ToProto();
                        producedShapeIds.Add(shape.ShapeId);
                        lastShape = shape;
                        currentShapeId = shape.ShapeId;
                        break;
                    }
                    case "ai.sweep.helix":
                    case "shape.helical_sweep":
                    case "cad.feature.helix":
                    case "eng.helix_solid":
                    {
                        var shape = await _store.CreateHelicalSweepAsync(
                            GetCenter(resolvedParams),
                            GetFloat(
                                resolvedParams,
                                "profile_radius_mm",
                                GetFloat(
                                    resolvedParams,
                                    "wire_radius_mm",
                                    GetFloat(resolvedParams, "wire_radius", GetFloat(resolvedParams, "beam_radius_mm", 3f)))),
                            GetFloat(
                                resolvedParams,
                                "helix_radius_mm",
                                GetFloat(resolvedParams, "coil_radius", GetFloat(resolvedParams, "radius_mm", GetFloat(resolvedParams, "radius", 20f)))),
                            GetFloat(resolvedParams, "pitch_mm", GetFloat(resolvedParams, "pitch", 10f)),
                            GetFloat(resolvedParams, "height_mm", GetFloat(resolvedParams, "height", GetFloat(resolvedParams, "length_mm", 60f))),
                            GetFloat(resolvedParams, "turns", GetFloat(resolvedParams, "turn_count", 0f)),
                            GetFloat(resolvedParams, "taper_angle_deg", GetFloat(resolvedParams, "cone_angle_deg", 0f)),
                            GetString(resolvedParams, "profile_shape"),
                            GetFloat(resolvedParams, "profile_width_mm", 0f),
                            GetFloat(resolvedParams, "profile_height_mm", 0f),
                            GetBool(resolvedParams, "round_cap", true),
                            GetString(resolvedParams, "label"),
                            cancellationToken);
                        stepResult.Shape = shape.ToProto();
                        producedShapeIds.Add(shape.ShapeId);
                        lastShape = shape;
                        currentShapeId = shape.ShapeId;
                        break;
                    }
                    case "import.mesh":
                    case "convert.mesh_to_voxel":
                    {
                        var sourcePath = GetRequiredString(resolvedParams, "path", "source", "source_path");
                        var shape = await _store.ImportMeshAsync(
                            sourcePath,
                            GetString(resolvedParams, "format"),
                            GetFloat(resolvedParams, "scale_factor", GetFloat(resolvedParams, "post_scale", 1f)),
                            GetBool(resolvedParams, "center_on_origin", true),
                            GetVector3(resolvedParams, "translation_mm"),
                            GetFloat(resolvedParams, "smoothen_mm", GetFloat(resolvedParams, "smooth", 0f)),
                            GetString(resolvedParams, "label"),
                            cancellationToken);
                        stepResult.Shape = shape.ToProto();
                        producedShapeIds.Add(shape.ShapeId);
                        lastShape = shape;
                        currentShapeId = shape.ShapeId;
                        break;
                    }
                    case "bool.union":
                    {
                        var shape = await _store.BoolUnionAsync(
                            GetRequiredString(resolvedParams, "shape_a_id"),
                            GetRequiredString(resolvedParams, "shape_b_id"),
                            GetString(resolvedParams, "label"),
                            cancellationToken);
                        stepResult.Shape = shape.ToProto();
                        producedShapeIds.Add(shape.ShapeId);
                        lastShape = shape;
                        currentShapeId = shape.ShapeId;
                        break;
                    }
                    case "bool.subtract":
                    {
                        var shape = await _store.BoolSubtractAsync(
                            GetRequiredString(resolvedParams, "shape_a_id"),
                            GetRequiredString(resolvedParams, "shape_b_id"),
                            GetString(resolvedParams, "label"),
                            cancellationToken);
                        stepResult.Shape = shape.ToProto();
                        producedShapeIds.Add(shape.ShapeId);
                        lastShape = shape;
                        currentShapeId = shape.ShapeId;
                        break;
                    }
                    case "bool.intersect":
                    {
                        var shape = await _store.BoolIntersectAsync(
                            GetRequiredString(resolvedParams, "shape_a_id"),
                            GetRequiredString(resolvedParams, "shape_b_id"),
                            GetString(resolvedParams, "label"),
                            cancellationToken);
                        stepResult.Shape = shape.ToProto();
                        producedShapeIds.Add(shape.ShapeId);
                        lastShape = shape;
                        currentShapeId = shape.ShapeId;
                        break;
                    }
                    case "mesh.offset":
                    {
                        var shape = await _store.OffsetAsync(
                            GetShapeId(resolvedParams, currentShapeId),
                            GetFloat(resolvedParams, "dist_mm", GetFloat(resolvedParams, "distance_mm", 1f)),
                            GetString(resolvedParams, "label"),
                            cancellationToken);
                        stepResult.Shape = shape.ToProto();
                        producedShapeIds.Add(shape.ShapeId);
                        lastShape = shape;
                        currentShapeId = shape.ShapeId;
                        break;
                    }
                    case "mesh.shell":
                    {
                        var shape = await _store.ShellAsync(
                            GetShapeId(resolvedParams, currentShapeId),
                            GetFloat(resolvedParams, "thickness_mm", 3f),
                            GetFloat(resolvedParams, "inner_offset_mm", 0f),
                            GetFloat(resolvedParams, "outer_offset_mm", 0f),
                            GetFloat(resolvedParams, "smooth_inner_mm", 0f),
                            GetString(resolvedParams, "label"),
                            cancellationToken);
                        stepResult.Shape = shape.ToProto();
                        producedShapeIds.Add(shape.ShapeId);
                        lastShape = shape;
                        currentShapeId = shape.ShapeId;
                        break;
                    }
                    case "mesh.fillet":
                    {
                        var shape = await _store.FilletAsync(
                            GetShapeId(resolvedParams, currentShapeId),
                            GetFloat(resolvedParams, "radius_mm", 2f),
                            GetString(resolvedParams, "label"),
                            cancellationToken);
                        stepResult.Shape = shape.ToProto();
                        producedShapeIds.Add(shape.ShapeId);
                        lastShape = shape;
                        currentShapeId = shape.ShapeId;
                        break;
                    }
                    case "mesh.smooth":
                    {
                        var shape = await _store.SmoothenAsync(
                            GetShapeId(resolvedParams, currentShapeId),
                            GetFloat(resolvedParams, "dist_mm", GetFloat(resolvedParams, "distance_mm", 1f)),
                            GetString(resolvedParams, "label"),
                            cancellationToken);
                        stepResult.Shape = shape.ToProto();
                        producedShapeIds.Add(shape.ShapeId);
                        lastShape = shape;
                        currentShapeId = shape.ShapeId;
                        break;
                    }
                    case "ai.lattice.gyroid":
                    {
                        var shape = await _store.CreateTpmsAsync(
                            BuildTpmsRecipe(resolvedParams, TpmsPattern.Gyroid),
                            GetFloat(resolvedParams, "bounding_radius_mm", GetFloat(resolvedParams, "radius_mm", 0f)),
                            GetFloat(resolvedParams, "box_size_mm", GetFloat(resolvedParams, "box_size", GetFloat(resolvedParams, "size_mm", 0f))),
                            GetBounds(resolvedParams),
                            GetString(resolvedParams, "reference_shape_id"),
                            GetString(resolvedParams, "label"),
                            cancellationToken);
                        stepResult.Shape = shape.ToProto();
                        producedShapeIds.Add(shape.ShapeId);
                        lastShape = shape;
                        currentShapeId = shape.ShapeId;
                        break;
                    }
                    case "ai.lattice.schwartz":
                    case "ai.lattice.schwarz_p":
                    case "ai.lattice.diamond":
                    case "geo.tpms":
                    {
                        var pattern = command.Type switch
                        {
                            "ai.lattice.schwartz" => TpmsPattern.SchwarzP,
                            "ai.lattice.schwarz_p" => TpmsPattern.SchwarzP,
                            "ai.lattice.diamond" => TpmsPattern.Diamond,
                            _ => ParseTpmsPattern(GetString(resolvedParams, "type"), TpmsPattern.Gyroid),
                        };

                        var shape = await _store.CreateTpmsAsync(
                            BuildTpmsRecipe(resolvedParams, pattern),
                            GetFloat(resolvedParams, "bounding_radius_mm", GetFloat(resolvedParams, "radius_mm", 0f)),
                            GetFloat(resolvedParams, "box_size_mm", GetFloat(resolvedParams, "box_size", GetFloat(resolvedParams, "size_mm", 0f))),
                            GetBounds(resolvedParams),
                            GetString(resolvedParams, "reference_shape_id"),
                            GetString(resolvedParams, "label"),
                            cancellationToken);
                        stepResult.Shape = shape.ToProto();
                        producedShapeIds.Add(shape.ShapeId);
                        lastShape = shape;
                        currentShapeId = shape.ShapeId;
                        break;
                    }
                    case "ai.lattice.voronoi":
                    {
                        var referenceShapeId = GetString(resolvedParams, "reference_shape_id");
                        var center = GetCenter(resolvedParams);
                        var beamRadius = GetFloat(resolvedParams, "beam_radius_mm", GetFloat(resolvedParams, "beam_radius", 1.4f));
                        var nodeCount = GetInt(resolvedParams, "node_count", GetInt(resolvedParams, "cell_count", 50));
                        var seed = GetInt(resolvedParams, "seed", 42);

                        ShapeSnapshot shape;
                        if (!string.IsNullOrWhiteSpace(referenceShapeId))
                        {
                            shape = await _store.FillVoronoiAsync(
                                referenceShapeId,
                                nodeCount,
                                beamRadius,
                                GetFloat(resolvedParams, "wall_thickness_mm", GetFloat(resolvedParams, "shell_thickness_mm", 0f)),
                                seed,
                                GetString(resolvedParams, "label"),
                                cancellationToken);
                        }
                        else
                        {
                            var radius = GetFloat(resolvedParams, "bounding_radius_mm", GetFloat(resolvedParams, "radius_mm", 0f));
                            if (radius > 0f)
                            {
                                shape = await _store.CreateVoronoiSphereAsync(
                                    center,
                                    radius,
                                    nodeCount,
                                    beamRadius,
                                    seed,
                                    GetString(resolvedParams, "label"),
                                    cancellationToken);
                            }
                            else
                            {
                                shape = await _store.CreateVoronoiBoxAsync(
                                    center,
                                    GetSizeVector(resolvedParams, GetFloat(resolvedParams, "size_mm", 60f)),
                                    nodeCount,
                                    beamRadius,
                                    seed,
                                    GetString(resolvedParams, "label"),
                                    cancellationToken);
                            }
                        }

                        stepResult.Shape = shape.ToProto();
                        producedShapeIds.Add(shape.ShapeId);
                        lastShape = shape;
                        currentShapeId = shape.ShapeId;
                        break;
                    }
                    case "geo.voronoi_sphere":
                    {
                        var shape = await _store.CreateVoronoiSphereAsync(
                            GetCenter(resolvedParams),
                            GetFloat(resolvedParams, "radius", GetFloat(resolvedParams, "radius_mm", 40f)),
                            GetInt(resolvedParams, "cell_count", GetInt(resolvedParams, "node_count", 80)),
                            GetFloat(resolvedParams, "beam_radius", GetFloat(resolvedParams, "beam_radius_mm", 1.5f)),
                            GetInt(resolvedParams, "seed", 42),
                            GetString(resolvedParams, "label"),
                            cancellationToken);
                        stepResult.Shape = shape.ToProto();
                        producedShapeIds.Add(shape.ShapeId);
                        lastShape = shape;
                        currentShapeId = shape.ShapeId;
                        break;
                    }
                    case "geo.voronoi_box":
                    {
                        var shape = await _store.CreateVoronoiBoxAsync(
                            GetCenter(resolvedParams),
                            GetSizeVector(resolvedParams, GetFloat(resolvedParams, "size_mm", 60f)),
                            GetInt(resolvedParams, "cell_count", GetInt(resolvedParams, "node_count", 80)),
                            GetFloat(resolvedParams, "beam_radius", GetFloat(resolvedParams, "beam_radius_mm", 1.2f)),
                            GetInt(resolvedParams, "seed", 42),
                            GetString(resolvedParams, "label"),
                            cancellationToken);
                        stepResult.Shape = shape.ToProto();
                        producedShapeIds.Add(shape.ShapeId);
                        lastShape = shape;
                        currentShapeId = shape.ShapeId;
                        break;
                    }
                    case "geo.voronoi_fill":
                    {
                        var shape = await _store.FillVoronoiAsync(
                            GetRequiredString(resolvedParams, "source", "shape_id", "reference_shape_id", "object_id"),
                            GetInt(resolvedParams, "cell_count", 80),
                            GetFloat(resolvedParams, "beam_radius", GetFloat(resolvedParams, "beam_radius_mm", 1.2f)),
                            GetFloat(resolvedParams, "wall_thickness", GetFloat(resolvedParams, "wall_thickness_mm", 2f)),
                            GetInt(resolvedParams, "seed", 42),
                            GetString(resolvedParams, "label"),
                            cancellationToken);
                        stepResult.Shape = shape.ToProto();
                        producedShapeIds.Add(shape.ShapeId);
                        lastShape = shape;
                        currentShapeId = shape.ShapeId;
                        break;
                    }
                    case "lattice.volume":
                    case "lattice.cell_array":
                    case "lattice.advanced":
                    {
                        var cellArray = GetObject(resolvedParams, "cell_array");
                        var latticeTypeSpec = GetObject(resolvedParams, "lattice_type_spec");
                        var beamThickness = GetObject(resolvedParams, "beam_thickness");
                        var latticeType = GetString(latticeTypeSpec, "topology");
                        if (string.IsNullOrWhiteSpace(latticeType))
                        {
                            latticeType = GetString(resolvedParams, "lattice_type");
                        }

                        var volumeType = GetString(cellArray, "volume_type");
                        if (string.IsNullOrWhiteSpace(volumeType))
                        {
                            volumeType = GetString(resolvedParams, "volume_type");
                        }

                        var shape = await _store.CreateVolumeLatticeAsync(
                            ParseLatticeTopology(latticeType, LatticeTopology.Grid),
                            ParseVolumeType(volumeType, cellArray.Count > 0 ? cellArray : resolvedParams),
                            GetCenter(resolvedParams),
                            GetSizeVector(cellArray.Count > 0 ? cellArray : resolvedParams, GetFloat(resolvedParams, "size_mm", 60f)),
                            GetFloat(cellArray, "radius_mm", GetFloat(resolvedParams, "radius_mm", GetFloat(resolvedParams, "bounding_radius_mm", 30f))),
                            GetFloat(cellArray, "height_mm", GetFloat(resolvedParams, "height_mm", GetFloat(resolvedParams, "length_mm", 80f))),
                            GetFloat(cellArray, "cell_size_mm", GetFloat(resolvedParams, "cell_size_mm", GetFloat(resolvedParams, "cell_size", 10f))),
                            GetFloat(beamThickness, "radius_mm", GetFloat(resolvedParams, "beam_radius_mm", GetFloat(resolvedParams, "beam_radius", 1.5f))),
                            GetInt(cellArray, "node_count", GetInt(resolvedParams, "node_count", GetInt(resolvedParams, "cell_count", 0))),
                            GetInt(resolvedParams, "seed", 42),
                            GetString(resolvedParams, "label"),
                            cancellationToken);
                        stepResult.Shape = shape.ToProto();
                        producedShapeIds.Add(shape.ShapeId);
                        lastShape = shape;
                        currentShapeId = shape.ShapeId;
                        break;
                    }
                    case "lattice.conformal":
                    case "lattice.conformal_array":
                    {
                        var cellArray = GetObject(resolvedParams, "cell_array");
                        var latticeTypeSpec = GetObject(resolvedParams, "lattice_type_spec");
                        var beamThickness = GetObject(resolvedParams, "beam_thickness");
                        var latticeType = GetString(latticeTypeSpec, "topology");
                        if (string.IsNullOrWhiteSpace(latticeType))
                        {
                            latticeType = GetString(resolvedParams, "lattice_type");
                        }

                        var shape = await _store.CreateConformalLatticeAsync(
                            GetShapeId(resolvedParams, currentShapeId),
                            ParseLatticeTopology(latticeType, LatticeTopology.Grid),
                            GetFloat(cellArray, "cell_size_mm", GetFloat(resolvedParams, "cell_size_mm", GetFloat(resolvedParams, "cell_size", 8f))),
                            GetFloat(beamThickness, "radius_mm", GetFloat(resolvedParams, "beam_radius_mm", GetFloat(resolvedParams, "beam_radius", 1.25f))),
                            GetInt(cellArray, "u_count", GetInt(resolvedParams, "u_count", GetInt(resolvedParams, "circumferential_count", 0))),
                            GetInt(cellArray, "v_count", GetInt(resolvedParams, "v_count", GetInt(resolvedParams, "polar_count", 0))),
                            GetInt(cellArray, "layers", GetInt(resolvedParams, "layers", 1)),
                            GetFloat(resolvedParams, "surface_offset_mm", 0.8f),
                            GetString(resolvedParams, "label"),
                            cancellationToken);
                        stepResult.Shape = shape.ToProto();
                        producedShapeIds.Add(shape.ShapeId);
                        lastShape = shape;
                        currentShapeId = shape.ShapeId;
                        break;
                    }
                    case "bool.smooth_union":
                    {
                        var shape = await _store.SmoothBooleanAsync(
                            GetRequiredString(resolvedParams, "shape_a_id"),
                            GetRequiredString(resolvedParams, "shape_b_id"),
                            SmoothBooleanOperation.Union,
                            GetFloat(resolvedParams, "blend_radius_mm", GetFloat(resolvedParams, "smooth_radius_mm", 2.5f)),
                            GetString(resolvedParams, "label"),
                            cancellationToken);
                        stepResult.Shape = shape.ToProto();
                        producedShapeIds.Add(shape.ShapeId);
                        lastShape = shape;
                        currentShapeId = shape.ShapeId;
                        break;
                    }
                    case "bool.smooth_subtract":
                    {
                        var shape = await _store.SmoothBooleanAsync(
                            GetRequiredString(resolvedParams, "shape_a_id"),
                            GetRequiredString(resolvedParams, "shape_b_id"),
                            SmoothBooleanOperation.Subtract,
                            GetFloat(resolvedParams, "blend_radius_mm", GetFloat(resolvedParams, "smooth_radius_mm", 2.5f)),
                            GetString(resolvedParams, "label"),
                            cancellationToken);
                        stepResult.Shape = shape.ToProto();
                        producedShapeIds.Add(shape.ShapeId);
                        lastShape = shape;
                        currentShapeId = shape.ShapeId;
                        break;
                    }
                    case "bool.smooth_intersect":
                    {
                        var shape = await _store.SmoothBooleanAsync(
                            GetRequiredString(resolvedParams, "shape_a_id"),
                            GetRequiredString(resolvedParams, "shape_b_id"),
                            SmoothBooleanOperation.Intersect,
                            GetFloat(resolvedParams, "blend_radius_mm", GetFloat(resolvedParams, "smooth_radius_mm", 2.5f)),
                            GetString(resolvedParams, "label"),
                            cancellationToken);
                        stepResult.Shape = shape.ToProto();
                        producedShapeIds.Add(shape.ShapeId);
                        lastShape = shape;
                        currentShapeId = shape.ShapeId;
                        break;
                    }
                    case "mesh.variable_fillet":
                    {
                        var shape = await _store.VariableFilletAsync(
                            GetShapeId(resolvedParams, currentShapeId),
                            GetFloat(resolvedParams, "min_radius_mm", GetFloat(resolvedParams, "radius_mm", 1f)),
                            GetFloat(resolvedParams, "max_radius_mm", GetFloat(resolvedParams, "radius_max_mm", GetFloat(resolvedParams, "radius_mm", 3f))),
                            GetString(resolvedParams, "mode"),
                            GetFloat(resolvedParams, "wavelength_mm", 18f),
                            GetString(resolvedParams, "axis"),
                            GetString(resolvedParams, "field_path"),
                            GetString(resolvedParams, "label"),
                            cancellationToken);
                        stepResult.Shape = shape.ToProto();
                        producedShapeIds.Add(shape.ShapeId);
                        lastShape = shape;
                        currentShapeId = shape.ShapeId;
                        break;
                    }
                    case "mesh.modulate":
                    case "mesh.modulate_volume":
                    case "field.modulate":
                    {
                        var shape = await _store.ModulateVolumeAsync(
                            GetShapeId(resolvedParams, currentShapeId),
                            ParseModulationMode(GetString(resolvedParams, "mode")),
                            GetFloat(resolvedParams, "amplitude_mm", GetFloat(resolvedParams, "amplitude", 1.6f)),
                            GetFloat(resolvedParams, "wavelength_mm", 18f),
                            GetString(resolvedParams, "axis"),
                            GetString(resolvedParams, "field_path"),
                            GetString(resolvedParams, "label"),
                            cancellationToken);
                        stepResult.Shape = shape.ToProto();
                        producedShapeIds.Add(shape.ShapeId);
                        lastShape = shape;
                        currentShapeId = shape.ShapeId;
                        break;
                    }
                    case "field.driven.shell":
                    {
                        var shape = await _store.FieldDrivenShellAsync(
                            GetShapeId(resolvedParams, currentShapeId),
                            GetRequiredString(resolvedParams, "field_path"),
                            GetFloat(resolvedParams, "min_thickness_mm", 1f),
                            GetFloat(resolvedParams, "max_thickness_mm", 4f),
                            GetFloat(resolvedParams, "threshold", 0.65f),
                            GetFloat(resolvedParams, "influence_radius_mm", 8f),
                            GetInt(resolvedParams, "sample_limit", 10),
                            GetString(resolvedParams, "label"),
                            cancellationToken);
                        stepResult.Shape = shape.ToProto();
                        producedShapeIds.Add(shape.ShapeId);
                        lastShape = shape;
                        currentShapeId = shape.ShapeId;
                        break;
                    }
                    case "field.driven.lattice":
                    {
                        var shape = await _store.FieldDrivenLatticeAsync(
                            GetShapeId(resolvedParams, currentShapeId),
                            GetRequiredString(resolvedParams, "field_path"),
                            GetFloat(resolvedParams, "min_beam_radius_mm", 0.8f),
                            GetFloat(resolvedParams, "max_beam_radius_mm", 2.0f),
                            GetFloat(resolvedParams, "cell_size_mm", 8f),
                            GetFloat(resolvedParams, "threshold", 0.65f),
                            GetInt(resolvedParams, "sample_limit", 12),
                            GetString(resolvedParams, "label"),
                            cancellationToken);
                        stepResult.Shape = shape.ToProto();
                        producedShapeIds.Add(shape.ShapeId);
                        lastShape = shape;
                        currentShapeId = shape.ShapeId;
                        break;
                    }
                    case "session.select":
                    {
                        currentShapeId = GetRequiredString(resolvedParams, "object_id", "shape_id", "target_id");
                        break;
                    }
                    case "measure.all":
                    {
                        var properties = await _store.GetPropertiesAsync(GetShapeId(resolvedParams, currentShapeId), cancellationToken);
                        stepResult.Properties = properties.ToProto();
                        break;
                    }
                    case "export.stl":
                    {
                        var export = await _store.ExportStlAsync(
                            GetShapeId(resolvedParams, currentShapeId),
                            BuildExportPath(resolvedParams, "kaiju_export.stl"),
                            cancellationToken);
                        stepResult.ExportResult = export.ToProto();
                        break;
                    }
                    case "export.vdb":
                    case "export.openvdb":
                    {
                        var export = await _store.ExportOpenVdbAsync(
                            GetShapeId(resolvedParams, currentShapeId),
                            BuildExportPath(resolvedParams, "kaiju_export.vdb"),
                            cancellationToken);
                        stepResult.ExportResult = export.ToProto();
                        break;
                    }
                    default:
                        throw new InvalidOperationException($"Unsupported geometry command '{command.Type}'.");
                }

                reply.Steps.Add(stepResult);
            }

            if (lastShape is not null)
            {
                reply.FinalShapeId = lastShape.ShapeId;
                reply.FinalMesh = lastShape.Mesh.ToProto();
                reply.FinalProperties = lastShape.Properties.ToProto();
            }
        }
        catch (Exception ex) when (ex is not OperationCanceledException)
        {
            _logger.LogError(ex, "Command sequence failed at step {Step}.", stepIndex);
            reply.Success = false;
            reply.Error = $"Step {stepIndex}: {ex.Message}";
        }

        return reply;
    }

    private static JsonObject ParseParams(string paramsJson)
    {
        if (string.IsNullOrWhiteSpace(paramsJson))
        {
            return new JsonObject();
        }

        var parsed = JsonNode.Parse(paramsJson);
        if (parsed is JsonObject jsonObject)
        {
            return jsonObject;
        }

        throw new InvalidOperationException("Command params_json must decode to a JSON object.");
    }

    private static JsonObject ResolvePlaceholders(JsonObject jsonObject, IReadOnlyList<string> producedShapeIds)
    {
        return (JsonObject)(ResolveNode(jsonObject, producedShapeIds) ?? new JsonObject());
    }

    private static JsonNode? ResolveNode(JsonNode? node, IReadOnlyList<string> producedShapeIds)
    {
        switch (node)
        {
            case null:
                return null;
            case JsonObject obj:
            {
                var copy = new JsonObject();
                foreach (var pair in obj)
                {
                    copy[pair.Key] = ResolveNode(pair.Value, producedShapeIds);
                }

                return copy;
            }
            case JsonArray array:
            {
                var copy = new JsonArray();
                foreach (var item in array)
                {
                    copy.Add(ResolveNode(item, producedShapeIds));
                }

                return copy;
            }
            case JsonValue value:
            {
                if (value.TryGetValue<string>(out var stringValue) &&
                    stringValue.StartsWith("$", StringComparison.Ordinal) &&
                    int.TryParse(stringValue[1..], NumberStyles.Integer, CultureInfo.InvariantCulture, out var placeholderIndex) &&
                    placeholderIndex >= 1 &&
                    placeholderIndex <= producedShapeIds.Count)
                {
                    return JsonValue.Create(producedShapeIds[placeholderIndex - 1]);
                }

                if (value.TryGetValue<string>(out stringValue) &&
                    string.Equals(stringValue, "__LAST_RESULT__", StringComparison.Ordinal) &&
                    producedShapeIds.Count > 0)
                {
                    return JsonValue.Create(producedShapeIds[^1]);
                }

                return value.DeepClone();
            }
            default:
                return node.DeepClone();
        }
    }

    private static string BuildExportPath(JsonObject parameters, string defaultFileName)
    {
        var explicitPath = GetString(parameters, "path");
        if (!string.IsNullOrWhiteSpace(explicitPath))
        {
            return explicitPath;
        }

        var fileName = GetString(parameters, "filename");
        if (!string.IsNullOrWhiteSpace(fileName))
        {
            return fileName;
        }

        return defaultFileName;
    }

    private static string GetShapeId(JsonObject parameters, string currentShapeId)
    {
        foreach (var key in new[] { "shape_id", "object_id", "target_id", "source_id", "source", "reference_shape_id" })
        {
            var value = GetString(parameters, key);
            if (!string.IsNullOrWhiteSpace(value))
            {
                return value;
            }
        }

        if (!string.IsNullOrWhiteSpace(currentShapeId))
        {
            return currentShapeId;
        }

        throw new InvalidOperationException("Expected a shape reference or an active session selection.");
    }

    private static string GetRequiredString(JsonObject parameters, params string[] keys)
    {
        foreach (var key in keys)
        {
            var value = GetString(parameters, key);
            if (!string.IsNullOrWhiteSpace(value))
            {
                return value;
            }
        }

        throw new InvalidOperationException($"Expected one of the keys [{string.Join(", ", keys)}] to be present.");
    }

    private static string GetString(JsonObject parameters, string key)
    {
        if (parameters[key] is JsonValue value)
        {
            if (value.TryGetValue<string>(out var stringValue))
            {
                return stringValue;
            }

            return value.ToJsonString().Trim('"');
        }

        return string.Empty;
    }

    private static JsonObject GetObject(JsonObject parameters, string key)
    {
        return parameters[key] as JsonObject ?? new JsonObject();
    }

    private static float GetFloat(JsonObject parameters, string key, float fallback)
    {
        if (parameters[key] is not JsonValue value)
        {
            return fallback;
        }

        if (value.TryGetValue<float>(out var floatValue))
        {
            return floatValue;
        }

        if (value.TryGetValue<double>(out var doubleValue))
        {
            return (float)doubleValue;
        }

        if (value.TryGetValue<int>(out var intValue))
        {
            return intValue;
        }

        if (value.TryGetValue<string>(out var stringValue) &&
            float.TryParse(stringValue, NumberStyles.Float, CultureInfo.InvariantCulture, out var parsed))
        {
            return parsed;
        }

        return fallback;
    }

    private static int GetInt(JsonObject parameters, string key, int fallback)
    {
        if (parameters[key] is not JsonValue value)
        {
            return fallback;
        }

        if (value.TryGetValue<int>(out var intValue))
        {
            return intValue;
        }

        if (value.TryGetValue<float>(out var floatValue))
        {
            return (int)MathF.Round(floatValue);
        }

        if (value.TryGetValue<double>(out var doubleValue))
        {
            return (int)Math.Round(doubleValue);
        }

        if (value.TryGetValue<string>(out var stringValue) &&
            int.TryParse(stringValue, NumberStyles.Integer, CultureInfo.InvariantCulture, out var parsed))
        {
            return parsed;
        }

        return fallback;
    }

    private static bool GetBool(JsonObject parameters, string key, bool fallback)
    {
        if (parameters[key] is not JsonValue value)
        {
            return fallback;
        }

        if (value.TryGetValue<bool>(out var boolValue))
        {
            return boolValue;
        }

        if (value.TryGetValue<string>(out var stringValue))
        {
            if (bool.TryParse(stringValue, out var parsed))
            {
                return parsed;
            }

            if (string.Equals(stringValue, "1", StringComparison.Ordinal))
            {
                return true;
            }

            if (string.Equals(stringValue, "0", StringComparison.Ordinal))
            {
                return false;
            }
        }

        return fallback;
    }

    private static System.Numerics.Vector3 GetVector3(JsonObject parameters, string key)
    {
        if (parameters[key] is JsonObject vectorObject)
        {
            return new System.Numerics.Vector3(
                GetFloat(vectorObject, "x", 0f),
                GetFloat(vectorObject, "y", 0f),
                GetFloat(vectorObject, "z", 0f));
        }

        if (string.Equals(key, "center", StringComparison.OrdinalIgnoreCase) ||
            string.Equals(key, "translation_mm", StringComparison.OrdinalIgnoreCase))
        {
            return new System.Numerics.Vector3(
                GetFloat(parameters, "x", 0f),
                GetFloat(parameters, "y", 0f),
                GetFloat(parameters, "z", 0f));
        }

        return System.Numerics.Vector3.Zero;
    }

    private static NumericVector3 GetCenter(JsonObject parameters)
    {
        return GetVector3(parameters, "center");
    }

    private static BBox3? GetBounds(JsonObject parameters)
    {
        if (parameters["bounds"] is not JsonObject boundsObject)
        {
            return null;
        }

        if (boundsObject["min"] is not JsonObject minObject || boundsObject["max"] is not JsonObject maxObject)
        {
            return null;
        }

        return new BBox3(
            GetVector3(boundsObject, "min"),
            GetVector3(boundsObject, "max"));
    }

    private static NumericVector3 GetSizeVector(JsonObject parameters, float fallbackUniformSize)
    {
        var defaultSize = MathF.Max(fallbackUniformSize, 1f);
        return new NumericVector3(
            GetFloat(parameters, "size_x_mm", GetFloat(parameters, "size_x", defaultSize)),
            GetFloat(parameters, "size_y_mm", GetFloat(parameters, "size_y", defaultSize)),
            GetFloat(parameters, "size_z_mm", GetFloat(parameters, "size_z", defaultSize)));
    }

    private static TpmsRecipe BuildTpmsRecipe(JsonObject parameters, TpmsPattern fallbackPattern)
    {
        return new TpmsRecipe(
            ParseTpmsPattern(GetString(parameters, "type"), fallbackPattern),
            GetFloat(parameters, "cell_size_mm", GetFloat(parameters, "cell_size", 12f)),
            GetFloat(parameters, "wall_thickness_mm", GetFloat(parameters, "thickness_mm", GetFloat(parameters, "thickness", 2f))),
            GetFloat(parameters, "iso_level", 0f),
            GetBool(parameters, "solid", false) || string.Equals(GetString(parameters, "variant"), "solid", StringComparison.OrdinalIgnoreCase)
                ? TpmsVariant.Solid
                : TpmsVariant.Walled,
            ParseCellSizeMode(GetString(parameters, "cell_size_mode")),
            GetFloat(parameters, "min_cell_size_mm", GetFloat(parameters, "min_unit_size_mm", 0f)),
            GetFloat(parameters, "max_cell_size_mm", GetFloat(parameters, "max_unit_size_mm", 0f)),
            GetCenter(parameters));
    }

    private static TpmsPattern ParseTpmsPattern(string value, TpmsPattern fallback)
    {
        return NormalizeToken(value) switch
        {
            "" => fallback,
            "gyroid" => TpmsPattern.Gyroid,
            "schwartz" => TpmsPattern.SchwarzP,
            "schwarzp" => TpmsPattern.SchwarzP,
            "schwarz_p" => TpmsPattern.SchwarzP,
            "schwarzd" => TpmsPattern.SchwarzD,
            "schwarz_d" => TpmsPattern.SchwarzD,
            "diamond" => TpmsPattern.Diamond,
            "lidinoid" => TpmsPattern.Lidinoid,
            "neovius" => TpmsPattern.Neovius,
            "iwp" => TpmsPattern.Iwp,
            "frd" => TpmsPattern.Frd,
            "fischerkoch" => TpmsPattern.Frd,
            "fischer_koch" => TpmsPattern.Frd,
            _ => fallback,
        };
    }

    private static TpmsCellSizeMode ParseCellSizeMode(string value)
    {
        return NormalizeToken(value) switch
        {
            "axialx" => TpmsCellSizeMode.AxialX,
            "axial_x" => TpmsCellSizeMode.AxialX,
            "axialy" => TpmsCellSizeMode.AxialY,
            "axial_y" => TpmsCellSizeMode.AxialY,
            "axialz" => TpmsCellSizeMode.AxialZ,
            "axial_z" => TpmsCellSizeMode.AxialZ,
            "radial" => TpmsCellSizeMode.Radial,
            _ => TpmsCellSizeMode.None,
        };
    }

    private static LatticeTopology ParseLatticeTopology(string value, LatticeTopology fallback)
    {
        return NormalizeToken(value) switch
        {
            "" => fallback,
            "grid" => LatticeTopology.Grid,
            "octet" => LatticeTopology.Octet,
            "tetra" => LatticeTopology.Tetrahedral,
            "tetrahedral" => LatticeTopology.Tetrahedral,
            "bcc" => LatticeTopology.Bcc,
            "fcc" => LatticeTopology.Fcc,
            "diamond" => LatticeTopology.Diamond,
            "kelvin" => LatticeTopology.Kelvin,
            "voronoi" => LatticeTopology.Voronoi,
            _ => fallback,
        };
    }

    private static LatticeVolumeType ParseVolumeType(string value, JsonObject parameters)
    {
        var normalized = NormalizeToken(value);
        if (normalized == "sphere")
        {
            return LatticeVolumeType.Sphere;
        }

        if (normalized == "cylinder" || normalized == "cylindrical")
        {
            return LatticeVolumeType.Cylinder;
        }

        if (normalized == "box" || normalized == "rectangular")
        {
            return LatticeVolumeType.Box;
        }

        return GetFloat(parameters, "radius_mm", GetFloat(parameters, "bounding_radius_mm", 0f)) > 0f &&
               GetFloat(parameters, "height_mm", GetFloat(parameters, "length_mm", 0f)) <= 0f
            ? LatticeVolumeType.Sphere
            : GetFloat(parameters, "height_mm", GetFloat(parameters, "length_mm", 0f)) > 0f &&
              GetFloat(parameters, "radius_mm", GetFloat(parameters, "bounding_radius_mm", 0f)) > 0f
                ? LatticeVolumeType.Cylinder
                : LatticeVolumeType.Box;
    }

    private static VolumetricModulationMode ParseModulationMode(string value)
    {
        return NormalizeToken(value) switch
        {
            "ripple" => VolumetricModulationMode.Ripple,
            "gyroid" => VolumetricModulationMode.Gyroid,
            "checker" => VolumetricModulationMode.Checker,
            "field" => VolumetricModulationMode.Field,
            _ => VolumetricModulationMode.Sine,
        };
    }

    private static string NormalizeToken(string value)
    {
        return value.Trim().ToLowerInvariant().Replace("-", "_").Replace(" ", "_");
    }
}
