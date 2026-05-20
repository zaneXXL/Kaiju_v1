using System.Numerics;
using PicoGK;
using NumericVector3 = System.Numerics.Vector3;

namespace Kaiju.Server;

internal enum LatticeTopology
{
    Grid,
    Octet,
    Tetrahedral,
    Bcc,
    Fcc,
    Diamond,
    Kelvin,
    Voronoi,
}

internal enum LatticeVolumeType
{
    Box,
    Sphere,
    Cylinder,
}

internal sealed record VolumeLatticeRecipe(
    LatticeTopology Topology,
    LatticeVolumeType VolumeType,
    NumericVector3 Center,
    NumericVector3 SizeMm,
    float RadiusMm,
    float HeightMm,
    float CellSizeMm,
    float BeamRadiusMm,
    int NodeCount,
    int Seed);

internal sealed record ConformalLatticeRecipe(
    LatticeTopology Topology,
    float CellSizeMm,
    float BeamRadiusMm,
    int UCount,
    int VCount,
    int Layers,
    float SurfaceOffsetMm);

internal static class AdvancedLatticeFactory
{
    public static Voxels BuildVolumeLattice(VolumeLatticeRecipe recipe)
    {
        var graph = new LatticeGraph();
        switch (recipe.Topology)
        {
            case LatticeTopology.Grid:
                BuildGrid(graph, recipe);
                break;
            case LatticeTopology.Bcc:
                BuildBcc(graph, recipe);
                break;
            case LatticeTopology.Fcc:
                BuildFcc(graph, recipe, addOctetBracing: false);
                break;
            case LatticeTopology.Octet:
                BuildFcc(graph, recipe, addOctetBracing: true);
                break;
            case LatticeTopology.Tetrahedral:
                BuildTetrahedral(graph, recipe);
                break;
            case LatticeTopology.Diamond:
                BuildDiamond(graph, recipe);
                break;
            case LatticeTopology.Kelvin:
                BuildKelvin(graph, recipe);
                break;
            default:
                throw new InvalidOperationException($"Unsupported volume lattice topology '{recipe.Topology}'.");
        }

        using var lattice = graph.ToLattice(recipe.BeamRadiusMm);
        return new Voxels(lattice);
    }

    public static Voxels BuildConformalLattice(Voxels host, ConformalLatticeRecipe recipe)
    {
        var graph = new LatticeGraph();
        var bounds = host.oCalculateBoundingBox();
        var center = bounds.vecCenter();
        var approxRadius = MathF.Max(bounds.vecSize().Length() / 3.4f, recipe.CellSizeMm * 1.5f);
        var uCount = recipe.UCount > 0 ? recipe.UCount : Math.Max(8, (int)MathF.Ceiling((2f * MathF.PI * approxRadius) / MathF.Max(recipe.CellSizeMm, 1f)));
        var vCount = recipe.VCount > 0 ? recipe.VCount : Math.Max(6, (int)MathF.Ceiling((MathF.PI * approxRadius) / MathF.Max(recipe.CellSizeMm, 1f)));
        var layers = Math.Max(recipe.Layers, 1);
        var layerSpacing = MathF.Max(recipe.SurfaceOffsetMm, MathF.Max(recipe.BeamRadiusMm * 1.8f, recipe.CellSizeMm * 0.45f));
        var layerNodes = new List<List<List<NumericVector3?>>>();

        for (var layer = 0; layer < layers; layer++)
        {
            var shellNodes = new List<List<NumericVector3?>>();
            var offset = layer * layerSpacing + recipe.SurfaceOffsetMm;
            for (var v = 0; v <= vCount; v++)
            {
                var row = new List<NumericVector3?>();
                var phi = MathF.PI * v / MathF.Max(vCount, 1);
                for (var u = 0; u < uCount; u++)
                {
                    var theta = (2f * MathF.PI * u) / MathF.Max(uCount, 1);
                    var direction = SphericalDirection(theta, phi);
                    if (!host.bRayCastToSurface(center, direction, out var hitPoint))
                    {
                        row.Add(null);
                        continue;
                    }

                    var normal = host.vecSurfaceNormal(hitPoint);
                    var sample = hitPoint - Vector3.Normalize(normal) * offset;
                    row.Add(sample);
                    graph.AddNode(sample);
                }

                shellNodes.Add(row);
            }

            layerNodes.Add(shellNodes);
        }

        for (var layer = 0; layer < layerNodes.Count; layer++)
        {
            ConnectConformalLayer(graph, layerNodes[layer], recipe.Topology);
            if (layer > 0)
            {
                ConnectLayerPairs(graph, layerNodes[layer - 1], layerNodes[layer], recipe.Topology);
            }
        }

        using var lattice = graph.ToLattice(recipe.BeamRadiusMm);
        using var latticeVoxels = new Voxels(lattice);
        latticeVoxels.BoolIntersect(host);
        return new Voxels(latticeVoxels);
    }

    public static Voxels BuildVoronoiSphere(
        NumericVector3 center,
        float radiusMm,
        int nodeCount,
        float beamRadiusMm,
        int seed)
    {
        var graph = new LatticeGraph();
        var points = GenerateRandomPoints(
            nodeCount,
            seed,
            point => Vector3.Distance(point, center) <= radiusMm,
            new BBox3(
                center - new NumericVector3(radiusMm, radiusMm, radiusMm),
                center + new NumericVector3(radiusMm, radiusMm, radiusMm)));
        ConnectNearestNeighbors(graph, points, 4, MathF.Max(radiusMm / 2.4f, beamRadiusMm * 8f), beamRadiusMm);

        using var lattice = graph.ToLattice(beamRadiusMm);
        return new Voxels(lattice);
    }

    public static Voxels BuildVoronoiBox(
        NumericVector3 center,
        NumericVector3 sizeMm,
        int nodeCount,
        float beamRadiusMm,
        int seed)
    {
        var half = sizeMm * 0.5f;
        var bounds = new BBox3(center - half, center + half);
        var graph = new LatticeGraph();
        var points = GenerateRandomPoints(nodeCount, seed, _ => true, bounds);
        ConnectNearestNeighbors(graph, points, 4, MathF.Max(sizeMm.Length() / 5.5f, beamRadiusMm * 8f), beamRadiusMm);

        using var lattice = graph.ToLattice(beamRadiusMm);
        return new Voxels(lattice);
    }

    public static Voxels FillVoronoiHost(
        Voxels host,
        int nodeCount,
        float beamRadiusMm,
        float wallThicknessMm,
        int seed)
    {
        var bounds = host.oCalculateBoundingBox();
        var graph = new LatticeGraph();
        var points = GenerateRandomPoints(
            nodeCount,
            seed,
            point => SignedDistanceSampler.SampleSignedDistance(host, point) <= -beamRadiusMm * 0.25f,
            bounds);
        ConnectNearestNeighbors(graph, points, 4, MathF.Max(bounds.vecSize().Length() / 8f, beamRadiusMm * 9f), beamRadiusMm);

        using var lattice = graph.ToLattice(beamRadiusMm);
        using var latticeVoxels = new Voxels(lattice);
        latticeVoxels.BoolIntersect(host);

        var result = new Voxels(latticeVoxels);
        if (wallThicknessMm > 0f)
        {
            using var shell = host.voxShell(-MathF.Abs(wallThicknessMm));
            result.BoolAdd(shell);
        }

        result.Smoothen(MathF.Max(beamRadiusMm * 0.2f, 0.2f));
        return result;
    }

    private static void BuildGrid(LatticeGraph graph, VolumeLatticeRecipe recipe)
    {
        var bounds = ResolveBounds(recipe);
        var cell = MathF.Max(recipe.CellSizeMm, 2f);

        for (var z = bounds.vecMin.Z; z <= bounds.vecMax.Z + 0.001f; z += cell)
        {
            for (var y = bounds.vecMin.Y; y <= bounds.vecMax.Y + 0.001f; y += cell)
            {
                for (var x = bounds.vecMin.X; x <= bounds.vecMax.X + 0.001f; x += cell)
                {
                    var point = new NumericVector3(x, y, z);
                    if (!ContainsPoint(recipe, point))
                    {
                        continue;
                    }

                    graph.AddNode(point);
                    TryConnect(graph, recipe, point, point + new NumericVector3(cell, 0f, 0f));
                    TryConnect(graph, recipe, point, point + new NumericVector3(0f, cell, 0f));
                    TryConnect(graph, recipe, point, point + new NumericVector3(0f, 0f, cell));
                }
            }
        }
    }

    private static void BuildBcc(LatticeGraph graph, VolumeLatticeRecipe recipe)
    {
        var bounds = ResolveBounds(recipe);
        var cell = MathF.Max(recipe.CellSizeMm, 2f);
        var min = bounds.vecMin;

        for (var z = min.Z; z <= bounds.vecMax.Z + 0.001f; z += cell)
        {
            for (var y = min.Y; y <= bounds.vecMax.Y + 0.001f; y += cell)
            {
                for (var x = min.X; x <= bounds.vecMax.X + 0.001f; x += cell)
                {
                    var origin = new NumericVector3(x, y, z);
                    var body = origin + new NumericVector3(cell * 0.5f, cell * 0.5f, cell * 0.5f);
                    if (!ContainsPoint(recipe, body))
                    {
                        continue;
                    }

                    graph.AddNode(body);
                    foreach (var corner in CubeCorners(origin, cell))
                    {
                        if (!ContainsPoint(recipe, corner))
                        {
                            continue;
                        }

                        graph.AddNode(corner);
                        graph.AddEdge(body, corner);
                    }
                }
            }
        }
    }

    private static void BuildFcc(LatticeGraph graph, VolumeLatticeRecipe recipe, bool addOctetBracing)
    {
        var bounds = ResolveBounds(recipe);
        var cell = MathF.Max(recipe.CellSizeMm, 2f);
        var min = bounds.vecMin;

        for (var z = min.Z; z <= bounds.vecMax.Z + 0.001f; z += cell)
        {
            for (var y = min.Y; y <= bounds.vecMax.Y + 0.001f; y += cell)
            {
                for (var x = min.X; x <= bounds.vecMax.X + 0.001f; x += cell)
                {
                    var origin = new NumericVector3(x, y, z);
                    var corners = CubeCorners(origin, cell)
                        .Where(point => ContainsPoint(recipe, point))
                        .ToArray();
                    foreach (var corner in corners)
                    {
                        graph.AddNode(corner);
                    }

                    var faceCenters = new[]
                    {
                        origin + new NumericVector3(0f, cell * 0.5f, cell * 0.5f),
                        origin + new NumericVector3(cell, cell * 0.5f, cell * 0.5f),
                        origin + new NumericVector3(cell * 0.5f, 0f, cell * 0.5f),
                        origin + new NumericVector3(cell * 0.5f, cell, cell * 0.5f),
                        origin + new NumericVector3(cell * 0.5f, cell * 0.5f, 0f),
                        origin + new NumericVector3(cell * 0.5f, cell * 0.5f, cell),
                    };

                    foreach (var faceCenter in faceCenters)
                    {
                        if (!ContainsPoint(recipe, faceCenter))
                        {
                            continue;
                        }

                        graph.AddNode(faceCenter);
                        foreach (var corner in corners.Where(corner => SharesFace(origin, cell, faceCenter, corner)))
                        {
                            graph.AddEdge(faceCenter, corner);
                        }
                    }

                    if (!addOctetBracing)
                    {
                        continue;
                    }

                    for (var index = 0; index < faceCenters.Length; index++)
                    {
                        for (var inner = index + 1; inner < faceCenters.Length; inner++)
                        {
                            if (!ContainsPoint(recipe, faceCenters[index]) || !ContainsPoint(recipe, faceCenters[inner]))
                            {
                                continue;
                            }

                            if (Vector3.Distance(faceCenters[index], faceCenters[inner]) <= cell * 0.75f + 0.001f)
                            {
                                graph.AddEdge(faceCenters[index], faceCenters[inner]);
                            }
                        }
                    }
                }
            }
        }
    }

    private static void BuildTetrahedral(LatticeGraph graph, VolumeLatticeRecipe recipe)
    {
        var bounds = ResolveBounds(recipe);
        var cell = MathF.Max(recipe.CellSizeMm, 2f);
        var min = bounds.vecMin;

        for (var zIndex = 0; min.Z + zIndex * cell <= bounds.vecMax.Z + 0.001f; zIndex++)
        {
            for (var yIndex = 0; min.Y + yIndex * cell <= bounds.vecMax.Y + 0.001f; yIndex++)
            {
                for (var xIndex = 0; min.X + xIndex * cell <= bounds.vecMax.X + 0.001f; xIndex++)
                {
                    var origin = min + new NumericVector3(xIndex * cell, yIndex * cell, zIndex * cell);
                    var center = origin + new NumericVector3(cell * 0.5f, cell * 0.5f, cell * 0.5f);
                    if (!ContainsPoint(recipe, center))
                    {
                        continue;
                    }

                    graph.AddNode(center);
                    var parity = (xIndex + yIndex + zIndex) % 2 == 0;
                    var corners = parity
                        ? new[]
                        {
                            origin,
                            origin + new NumericVector3(cell, cell, 0f),
                            origin + new NumericVector3(cell, 0f, cell),
                            origin + new NumericVector3(0f, cell, cell),
                        }
                        : new[]
                        {
                            origin + new NumericVector3(cell, 0f, 0f),
                            origin + new NumericVector3(0f, cell, 0f),
                            origin + new NumericVector3(0f, 0f, cell),
                            origin + new NumericVector3(cell, cell, cell),
                        };

                    foreach (var corner in corners)
                    {
                        if (!ContainsPoint(recipe, corner))
                        {
                            continue;
                        }

                        graph.AddNode(corner);
                        graph.AddEdge(center, corner);
                    }
                }
            }
        }
    }

    private static void BuildDiamond(LatticeGraph graph, VolumeLatticeRecipe recipe)
    {
        var basis = new[]
        {
            new NumericVector3(0f, 0f, 0f),
            new NumericVector3(0.25f, 0.25f, 0.25f),
            new NumericVector3(0.5f, 0.5f, 0f),
            new NumericVector3(0.75f, 0.75f, 0.25f),
            new NumericVector3(0.5f, 0f, 0.5f),
            new NumericVector3(0.75f, 0.25f, 0.75f),
            new NumericVector3(0f, 0.5f, 0.5f),
            new NumericVector3(0.25f, 0.75f, 0.75f),
        };
        var points = GenerateBasisPoints(recipe, basis);
        ConnectNearestNeighbors(graph, points, 4, MathF.Max(recipe.CellSizeMm * 0.58f, recipe.BeamRadiusMm * 6f), recipe.BeamRadiusMm);
    }

    private static void BuildKelvin(LatticeGraph graph, VolumeLatticeRecipe recipe)
    {
        var basis = new[]
        {
            new NumericVector3(0f, 0f, 0f),
            new NumericVector3(0.5f, 0.5f, 0.5f),
            new NumericVector3(0.5f, 0f, 0f),
            new NumericVector3(0f, 0.5f, 0f),
            new NumericVector3(0f, 0f, 0.5f),
            new NumericVector3(0.5f, 1f, 0.5f),
            new NumericVector3(1f, 0.5f, 0.5f),
            new NumericVector3(0.5f, 0.5f, 1f),
        };
        var points = GenerateBasisPoints(recipe, basis);
        ConnectNearestNeighbors(graph, points, 6, MathF.Max(recipe.CellSizeMm * 0.92f, recipe.BeamRadiusMm * 6f), recipe.BeamRadiusMm);
    }

    private static List<NumericVector3> GenerateBasisPoints(VolumeLatticeRecipe recipe, IReadOnlyList<NumericVector3> basis)
    {
        var points = new List<NumericVector3>();
        var bounds = ResolveBounds(recipe);
        var cell = MathF.Max(recipe.CellSizeMm, 2f);
        var min = bounds.vecMin - new NumericVector3(cell, cell, cell);
        var max = bounds.vecMax + new NumericVector3(cell, cell, cell);

        for (var z = min.Z; z <= max.Z + 0.001f; z += cell)
        {
            for (var y = min.Y; y <= max.Y + 0.001f; y += cell)
            {
                for (var x = min.X; x <= max.X + 0.001f; x += cell)
                {
                    var origin = new NumericVector3(x, y, z);
                    foreach (var fractional in basis)
                    {
                        var point = origin + fractional * cell;
                        if (ContainsPoint(recipe, point))
                        {
                            points.Add(point);
                        }
                    }
                }
            }
        }

        return points;
    }

    private static void ConnectNearestNeighbors(
        LatticeGraph graph,
        IReadOnlyList<NumericVector3> points,
        int maxNeighbors,
        float maxDistanceMm,
        float beamRadiusMm)
    {
        foreach (var point in points)
        {
            graph.AddNode(point);
        }

        for (var index = 0; index < points.Count; index++)
        {
            var neighbors = points
                .Select((candidate, inner) => new
                {
                    Point = candidate,
                    Index = inner,
                    Distance = inner == index ? float.MaxValue : Vector3.Distance(points[index], candidate),
                })
                .Where(item => item.Distance <= maxDistanceMm)
                .OrderBy(item => item.Distance)
                .Take(maxNeighbors);

            foreach (var neighbor in neighbors)
            {
                graph.AddEdge(points[index], neighbor.Point);
            }
        }
    }

    private static List<NumericVector3> GenerateRandomPoints(
        int targetCount,
        int seed,
        Func<NumericVector3, bool> predicate,
        BBox3 bounds)
    {
        var random = new Random(seed <= 0 ? 42 : seed);
        var points = new List<NumericVector3>();
        var attempts = Math.Max(targetCount * 80, 400);

        for (var attempt = 0; attempt < attempts && points.Count < targetCount; attempt++)
        {
            var point = bounds.vecRandomVectorInside(ref random);
            if (!predicate(point))
            {
                continue;
            }

            points.Add(point);
        }

        return points;
    }

    private static void TryConnect(LatticeGraph graph, VolumeLatticeRecipe recipe, NumericVector3 pointA, NumericVector3 pointB)
    {
        if (!ContainsPoint(recipe, pointA) || !ContainsPoint(recipe, pointB))
        {
            return;
        }

        graph.AddNode(pointA);
        graph.AddNode(pointB);
        graph.AddEdge(pointA, pointB);
    }

    private static void ConnectConformalLayer(LatticeGraph graph, IReadOnlyList<IReadOnlyList<NumericVector3?>> layer, LatticeTopology topology)
    {
        for (var v = 0; v < layer.Count; v++)
        {
            var nextV = Math.Min(v + 1, layer.Count - 1);
            for (var u = 0; u < layer[v].Count; u++)
            {
                var current = layer[v][u];
                if (!current.HasValue)
                {
                    continue;
                }

                var nextU = (u + 1) % layer[v].Count;
                AddEdgeIfPresent(graph, current, layer[v][nextU]);
                AddEdgeIfPresent(graph, current, layer[nextV][u]);

                if (topology is LatticeTopology.Octet or LatticeTopology.Diamond or LatticeTopology.Kelvin or LatticeTopology.Fcc or LatticeTopology.Bcc)
                {
                    AddEdgeIfPresent(graph, current, layer[nextV][nextU]);
                }

                if (topology is LatticeTopology.Tetrahedral or LatticeTopology.Kelvin)
                {
                    AddEdgeIfPresent(graph, current, layer[nextV][(u - 1 + layer[v].Count) % layer[v].Count]);
                }
            }
        }
    }

    private static void ConnectLayerPairs(
        LatticeGraph graph,
        IReadOnlyList<IReadOnlyList<NumericVector3?>> previous,
        IReadOnlyList<IReadOnlyList<NumericVector3?>> current,
        LatticeTopology topology)
    {
        for (var v = 0; v < Math.Min(previous.Count, current.Count); v++)
        {
            for (var u = 0; u < Math.Min(previous[v].Count, current[v].Count); u++)
            {
                AddEdgeIfPresent(graph, previous[v][u], current[v][u]);
                if (topology is LatticeTopology.Octet or LatticeTopology.Diamond or LatticeTopology.Kelvin)
                {
                    AddEdgeIfPresent(graph, previous[v][u], current[v][(u + 1) % current[v].Count]);
                }
            }
        }
    }

    private static void AddEdgeIfPresent(LatticeGraph graph, NumericVector3? pointA, NumericVector3? pointB)
    {
        if (pointA.HasValue && pointB.HasValue)
        {
            graph.AddEdge(pointA.Value, pointB.Value);
        }
    }

    private static NumericVector3 SphericalDirection(float theta, float phi)
    {
        var sinPhi = MathF.Sin(phi);
        return Vector3.Normalize(new NumericVector3(
            sinPhi * MathF.Cos(theta),
            sinPhi * MathF.Sin(theta),
            MathF.Cos(phi)));
    }

    private static IEnumerable<NumericVector3> CubeCorners(NumericVector3 origin, float cell)
    {
        yield return origin;
        yield return origin + new NumericVector3(cell, 0f, 0f);
        yield return origin + new NumericVector3(0f, cell, 0f);
        yield return origin + new NumericVector3(0f, 0f, cell);
        yield return origin + new NumericVector3(cell, cell, 0f);
        yield return origin + new NumericVector3(cell, 0f, cell);
        yield return origin + new NumericVector3(0f, cell, cell);
        yield return origin + new NumericVector3(cell, cell, cell);
    }

    private static bool SharesFace(NumericVector3 origin, float cell, NumericVector3 faceCenter, NumericVector3 corner)
    {
        var half = cell * 0.5f;
        return MathF.Abs(faceCenter.X - origin.X) <= 0.001f
               ? MathF.Abs(corner.X - origin.X) <= 0.001f
               : MathF.Abs(faceCenter.X - (origin.X + cell)) <= 0.001f
                   ? MathF.Abs(corner.X - (origin.X + cell)) <= 0.001f
                   : MathF.Abs(faceCenter.Y - origin.Y) <= 0.001f
                       ? MathF.Abs(corner.Y - origin.Y) <= 0.001f
                       : MathF.Abs(faceCenter.Y - (origin.Y + cell)) <= 0.001f
                           ? MathF.Abs(corner.Y - (origin.Y + cell)) <= 0.001f
                           : MathF.Abs(faceCenter.Z - origin.Z) <= 0.001f
                               ? MathF.Abs(corner.Z - origin.Z) <= 0.001f
                               : MathF.Abs(corner.Z - (origin.Z + cell)) <= 0.001f
                                 && MathF.Abs(faceCenter.Z - (origin.Z + cell)) <= 0.001f
                                 && half > 0f;
    }

    private static BBox3 ResolveBounds(VolumeLatticeRecipe recipe)
    {
        return recipe.VolumeType switch
        {
            LatticeVolumeType.Box => new BBox3(
                recipe.Center - recipe.SizeMm * 0.5f,
                recipe.Center + recipe.SizeMm * 0.5f),
            LatticeVolumeType.Sphere => new BBox3(
                recipe.Center - new NumericVector3(recipe.RadiusMm, recipe.RadiusMm, recipe.RadiusMm),
                recipe.Center + new NumericVector3(recipe.RadiusMm, recipe.RadiusMm, recipe.RadiusMm)),
            LatticeVolumeType.Cylinder => new BBox3(
                recipe.Center - new NumericVector3(recipe.RadiusMm, recipe.RadiusMm, recipe.HeightMm * 0.5f),
                recipe.Center + new NumericVector3(recipe.RadiusMm, recipe.RadiusMm, recipe.HeightMm * 0.5f)),
            _ => throw new InvalidOperationException($"Unsupported volume type '{recipe.VolumeType}'."),
        };
    }

    private static bool ContainsPoint(VolumeLatticeRecipe recipe, NumericVector3 point)
    {
        return recipe.VolumeType switch
        {
            LatticeVolumeType.Box => ResolveBounds(recipe).bContains(point),
            LatticeVolumeType.Sphere => Vector3.Distance(point, recipe.Center) <= recipe.RadiusMm,
            LatticeVolumeType.Cylinder => MathF.Sqrt(
                                              MathF.Pow(point.X - recipe.Center.X, 2f)
                                              + MathF.Pow(point.Y - recipe.Center.Y, 2f)) <= recipe.RadiusMm
                                          && MathF.Abs(point.Z - recipe.Center.Z) <= recipe.HeightMm * 0.5f,
            _ => false,
        };
    }
}

internal sealed class LatticeGraph
{
    private readonly Dictionary<string, NumericVector3> _nodes = new(StringComparer.Ordinal);
    private readonly HashSet<string> _edges = new(StringComparer.Ordinal);

    public void AddNode(NumericVector3 point)
    {
        _nodes[Key(point)] = point;
    }

    public void AddEdge(NumericVector3 pointA, NumericVector3 pointB)
    {
        var keyA = Key(pointA);
        var keyB = Key(pointB);
        if (string.Equals(keyA, keyB, StringComparison.Ordinal))
        {
            return;
        }

        AddNode(pointA);
        AddNode(pointB);
        var edgeKey = string.CompareOrdinal(keyA, keyB) < 0 ? $"{keyA}~{keyB}" : $"{keyB}~{keyA}";
        _edges.Add(edgeKey);
    }

    public Lattice ToLattice(float beamRadiusMm)
    {
        var lattice = new Lattice();
        foreach (var point in _nodes.Values)
        {
            lattice.AddSphere(point, beamRadiusMm * 1.08f);
        }

        foreach (var edge in _edges)
        {
            var parts = edge.Split('~', 2, StringSplitOptions.TrimEntries);
            var pointA = _nodes[parts[0]];
            var pointB = _nodes[parts[1]];
            lattice.AddBeam(pointA, beamRadiusMm, pointB, beamRadiusMm, true);
        }

        return lattice;
    }

    private static string Key(NumericVector3 point)
    {
        return $"{MathF.Round(point.X, 3):0.000}|{MathF.Round(point.Y, 3):0.000}|{MathF.Round(point.Z, 3):0.000}";
    }
}
