using System.Numerics;
using Kaiju.Proto;
using Leap71.ShapeKernel;
using PicoGK;
using NumericVector3 = System.Numerics.Vector3;

namespace Kaiju.Server;

public sealed partial class GeometryStore : IDisposable
{
    private readonly string _projectRoot;
    private readonly Library _library;
    private readonly FieldEngine _fieldEngine;
    private readonly SemaphoreSlim _mutex = new(1, 1);
    private readonly Dictionary<string, ShapeEntry> _shapeRegistry = new(StringComparer.Ordinal);
    private int _nextShapeId;
    private bool _disposed;

    public GeometryStore(float voxelSizeMm, string projectRoot, FieldEngine fieldEngine)
    {
        _projectRoot = projectRoot;
        _library = new Library(voxelSizeMm);
        _fieldEngine = fieldEngine;
    }

    public async Task<string> RunSmokeTestAsync(string outputPath, CancellationToken cancellationToken = default)
    {
        return await WithLockAsync(() =>
        {
            var targetPath = ResolveOutputPath(outputPath, ".stl");

            using var sphere = Voxels.voxSphere(NumericVector3.Zero, 50f);
            using var shell = sphere.voxShell(-3f);
            var gyroid = new ImplicitGyroid(12f, ImplicitGyroid.fGetThicknessRatio(3f, 12f));
            using var result = shell.voxIntersectImplicit(gyroid);
            using var mesh = result.mshAsMesh();

            mesh.SaveToStlFile(targetPath);
            return targetPath;
        }, cancellationToken);
    }

    internal Task<ShapeSnapshot> CreateSphereAsync(NumericVector3 center, float radiusMm, string label, CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            var voxels = Voxels.voxSphere(center, radiusMm);
            return RegisterShape(voxels, LabelOrDefault(label, "Sphere"));
        }, cancellationToken);
    }

    internal Task<ShapeSnapshot> CreateBoxAsync(NumericVector3 center, float lengthMm, float widthMm, float depthMm, string label, CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            using var mesh = Utils.mshCreateCube(new NumericVector3(lengthMm, widthMm, depthMm), center);
            var voxels = new Voxels(mesh);
            return RegisterShape(voxels, LabelOrDefault(label, "Box"));
        }, cancellationToken);
    }

    internal Task<ShapeSnapshot> CreateCylinderAsync(NumericVector3 center, float radiusMm, float lengthMm, string label, CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            using var mesh = Utils.mshCreateCylinder(new NumericVector3(radiusMm * 2f, radiusMm * 2f, lengthMm), center);
            var voxels = new Voxels(mesh);
            return RegisterShape(voxels, LabelOrDefault(label, "Cylinder"));
        }, cancellationToken);
    }

    internal Task<ShapeSnapshot> ImportMeshAsync(
        string path,
        string format,
        float scaleFactor,
        bool centerOnOrigin,
        NumericVector3 translationMm,
        float smoothenMm,
        string label,
        CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            var sourcePath = ResolveInputPath(path);
            var normalizedFormat = string.IsNullOrWhiteSpace(format)
                ? Path.GetExtension(sourcePath)
                : format;
            normalizedFormat = normalizedFormat.Trim().TrimStart('.').ToLowerInvariant();

            if (normalizedFormat != "stl")
            {
                throw new InvalidOperationException(
                    $"GeometryStore currently supports STL mesh import only. Received '{normalizedFormat}'.");
            }

            using var importedMesh = Mesh.mshFromStlFile(sourcePath);
            var scale = scaleFactor > 0f ? scaleFactor : 1f;
            var offset = translationMm;

            if (centerOnOrigin)
            {
                var scaledCenter = importedMesh.oBoundingBox().vecCenter() * scale;
                offset -= scaledCenter;
            }

            using var transformedMesh = importedMesh.mshCreateTransformed(
                new NumericVector3(scale, scale, scale),
                offset);

            var voxels = new Voxels(transformedMesh);
            if (smoothenMm > 0f)
            {
                voxels.Smoothen(smoothenMm);
            }

            return RegisterShape(voxels, LabelOrDefault(label, "ImportedMesh"));
        }, cancellationToken);
    }

    internal Task<ShapeSnapshot> BoolUnionAsync(string shapeAId, string shapeBId, string label, CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            var result = CloneShape(shapeAId);
            result.BoolAdd(GetShape(shapeBId).Voxels);
            return RegisterShape(result, LabelOrDefault(label, "Union"));
        }, cancellationToken);
    }

    internal Task<ShapeSnapshot> BoolSubtractAsync(string shapeAId, string shapeBId, string label, CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            var result = CloneShape(shapeAId);
            result.BoolSubtract(GetShape(shapeBId).Voxels);
            return RegisterShape(result, LabelOrDefault(label, "Subtract"));
        }, cancellationToken);
    }

    internal Task<ShapeSnapshot> BoolIntersectAsync(string shapeAId, string shapeBId, string label, CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            var result = CloneShape(shapeAId);
            result.BoolIntersect(GetShape(shapeBId).Voxels);
            return RegisterShape(result, LabelOrDefault(label, "Intersect"));
        }, cancellationToken);
    }

    internal Task<ShapeSnapshot> OffsetAsync(string shapeId, float distanceMm, string label, CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            var result = CloneShape(shapeId);
            result.Offset(distanceMm);
            return RegisterShape(result, LabelOrDefault(label, "Offset"));
        }, cancellationToken);
    }

    internal Task<ShapeSnapshot> ShellAsync(string shapeId, float thicknessMm, float innerOffsetMm, float outerOffsetMm, float smoothInnerMm, string label, CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            var source = GetShape(shapeId).Voxels;
            Voxels result;

            if (innerOffsetMm != 0f || outerOffsetMm != 0f)
            {
                result = source.voxShell(innerOffsetMm, outerOffsetMm, smoothInnerMm);
            }
            else
            {
                result = source.voxShell(-MathF.Abs(thicknessMm));
            }

            return RegisterShape(result, LabelOrDefault(label, "Shell"));
        }, cancellationToken);
    }

    internal Task<ShapeSnapshot> FilletAsync(string shapeId, float radiusMm, string label, CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            var result = CloneShape(shapeId);
            result.Fillet(radiusMm);
            return RegisterShape(result, LabelOrDefault(label, "Fillet"));
        }, cancellationToken);
    }

    internal Task<ShapeSnapshot> SmoothenAsync(string shapeId, float distanceMm, string label, CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            var result = CloneShape(shapeId);
            result.Smoothen(MathF.Abs(distanceMm));
            return RegisterShape(result, LabelOrDefault(label, "Smooth"));
        }, cancellationToken);
    }

    internal Task<ShapeSnapshot> RenderImplicitAsync(ImplicitSpec implicitSpec, BBox3 bounds, string label, CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            using var implicitShape = BuildImplicit(implicitSpec, bounds);
            var voxels = new Voxels(implicitShape.Shape, bounds);
            return RegisterShape(voxels, LabelOrDefault(label, "Implicit"));
        }, cancellationToken);
    }

    internal Task<ShapeSnapshot> IntersectImplicitAsync(string shapeId, ImplicitSpec implicitSpec, string label, CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            var result = CloneShape(shapeId);
            var bounds = GetShape(shapeId).Voxels.oCalculateBoundingBox();
            using var implicitShape = BuildImplicit(implicitSpec, bounds);
            result.IntersectImplicit(implicitShape.Shape);
            return RegisterShape(result, LabelOrDefault(label, "ImplicitIntersect"));
        }, cancellationToken);
    }

    internal Task<ShapeSnapshot> CreateLatticeAsync(IEnumerable<LatticeSphere> spheres, IEnumerable<BeamSegment> beams, string label, CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            using var lattice = new Lattice();

            foreach (var sphere in spheres)
            {
                lattice.AddSphere(sphere.Center.ToNumerics(), sphere.RadiusMm);
            }

            foreach (var beam in beams)
            {
                lattice.AddBeam(
                    beam.Start.ToNumerics(),
                    beam.StartRadiusMm,
                    beam.End.ToNumerics(),
                    beam.EndRadiusMm,
                    beam.RoundCap);
            }

            var voxels = new Voxels(lattice);
            return RegisterShape(voxels, LabelOrDefault(label, "Lattice"));
        }, cancellationToken);
    }

    internal Task<ShapeSnapshot> CreateGyroidAsync(CreateGyroidRequest request, CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            var implicitShape = new ImplicitGyroid(
                request.CellSizeMm > 0 ? request.CellSizeMm : 12f,
                ImplicitGyroid.fGetThicknessRatio(
                    request.WallThicknessMm > 0 ? request.WallThicknessMm : 2f,
                    request.CellSizeMm > 0 ? request.CellSizeMm : 12f));

            Voxels result;

            if (!string.IsNullOrWhiteSpace(request.ReferenceShapeId))
            {
                result = CloneShape(request.ReferenceShapeId);
                result.IntersectImplicit(implicitShape);
            }
            else
            {
                var bounds = ResolveGyroidBounds(request);
                result = new Voxels(implicitShape, bounds);

                if (request.BoundingRadiusMm > 0)
                {
                    using var sphere = Voxels.voxSphere(request.Center.ToNumerics(), request.BoundingRadiusMm);
                    result.BoolIntersect(sphere);
                }
            }

            return RegisterShape(result, LabelOrDefault(request.Label, "Gyroid"));
        }, cancellationToken);
    }

    internal Task<ShapeSnapshot> FieldDrivenShellAsync(
        string shapeId,
        string fieldPath,
        float minThicknessMm,
        float maxThicknessMm,
        float threshold,
        float influenceRadiusMm,
        int sampleLimit,
        string label,
        CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            var source = GetShape(shapeId).Voxels;
            var resolvedFieldPath = ResolveInputPath(fieldPath);
            var result = _fieldEngine.ApplyFieldDrivenShell(
                source,
                resolvedFieldPath,
                minThicknessMm,
                maxThicknessMm,
                threshold,
                influenceRadiusMm,
                sampleLimit);
            return RegisterShape(result, LabelOrDefault(label, "FieldDrivenShell"));
        }, cancellationToken);
    }

    internal Task<ShapeSnapshot> FieldDrivenLatticeAsync(
        string shapeId,
        string fieldPath,
        float minBeamRadiusMm,
        float maxBeamRadiusMm,
        float cellSizeMm,
        float threshold,
        int sampleLimit,
        string label,
        CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            var source = GetShape(shapeId).Voxels;
            var resolvedFieldPath = ResolveInputPath(fieldPath);
            var result = _fieldEngine.ApplyFieldDrivenLattice(
                source,
                resolvedFieldPath,
                minBeamRadiusMm,
                maxBeamRadiusMm,
                cellSizeMm,
                threshold,
                sampleLimit);
            return RegisterShape(result, LabelOrDefault(label, "FieldDrivenLattice"));
        }, cancellationToken);
    }

    internal Task<ExportSnapshot> ExportStlAsync(string shapeId, string path, CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            var targetPath = ResolveOutputPath(path, ".stl");
            using var mesh = GetShape(shapeId).Voxels.mshAsMesh();
            mesh.SaveToStlFile(targetPath);
            return new ExportSnapshot(shapeId, "stl", targetPath);
        }, cancellationToken);
    }

    internal Task<ExportSnapshot> ExportOpenVdbAsync(string shapeId, string path, CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            var targetPath = ResolveOutputPath(path, ".vdb");
            GetShape(shapeId).Voxels.SaveToVdbFile(targetPath);
            return new ExportSnapshot(shapeId, "vdb", targetPath);
        }, cancellationToken);
    }

    internal Task<PropertiesSnapshot> GetPropertiesAsync(string shapeId, CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            var entry = GetShape(shapeId);
            var properties = CaptureProperties(entry.Voxels);
            return new PropertiesSnapshot(shapeId, properties);
        }, cancellationToken);
    }

    internal Task<RayCastSnapshot> RayCastAsync(string shapeId, NumericVector3 origin, NumericVector3 direction, CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            var entry = GetShape(shapeId);
            if (!entry.Voxels.bRayCastToSurface(origin, direction, out var hitPoint))
            {
                return new RayCastSnapshot(shapeId, false, NumericVector3.Zero, NumericVector3.Zero);
            }

            var normal = entry.Voxels.vecSurfaceNormal(hitPoint);
            return new RayCastSnapshot(shapeId, true, hitPoint, normal);
        }, cancellationToken);
    }

    internal Task<ShapeSnapshot?> GetShapeSnapshotAsync(string shapeId, CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            if (!_shapeRegistry.TryGetValue(shapeId, out var entry))
            {
                return null;
            }

            return CaptureSnapshot(entry.ShapeId, entry.Label, entry.Voxels);
        }, cancellationToken);
    }

    public void Dispose()
    {
        if (_disposed)
        {
            return;
        }

        foreach (var entry in _shapeRegistry.Values)
        {
            entry.Voxels.Dispose();
        }

        _shapeRegistry.Clear();
        _library.Dispose();
        _mutex.Dispose();
        _disposed = true;
    }

    private async Task<T> WithLockAsync<T>(Func<T> action, CancellationToken cancellationToken)
    {
        await _mutex.WaitAsync(cancellationToken);
        try
        {
            return action();
        }
        finally
        {
            _mutex.Release();
        }
    }

    private ShapeSnapshot RegisterShape(Voxels voxels, string label)
    {
        var shapeId = $"shape_{Interlocked.Increment(ref _nextShapeId):000}";
        _shapeRegistry[shapeId] = new ShapeEntry(shapeId, label, voxels);
        return CaptureSnapshot(shapeId, label, voxels);
    }

    private ShapeEntry GetShape(string shapeId)
    {
        if (!_shapeRegistry.TryGetValue(shapeId, out var entry))
        {
            throw new KeyNotFoundException($"Unknown shape id '{shapeId}'.");
        }

        return entry;
    }

    private Voxels CloneShape(string shapeId)
    {
        return new Voxels(GetShape(shapeId).Voxels);
    }

    private static ShapeSnapshot CaptureSnapshot(string shapeId, string label, Voxels voxels)
    {
        using var mesh = voxels.mshAsMesh();
        var meshSnapshot = MeshSnapshot.FromMesh(mesh);
        var properties = CaptureProperties(voxels);
        return new ShapeSnapshot(shapeId, label, meshSnapshot, properties);
    }

    private static ShapePropertiesSnapshot CaptureProperties(Voxels voxels)
    {
        voxels.CalculateProperties(out var volumeCubicMm, out var bounds);
        return new ShapePropertiesSnapshot(volumeCubicMm, bounds);
    }

    private string ResolveOutputPath(string requestedPath, string extension)
    {
        var normalized = string.IsNullOrWhiteSpace(requestedPath)
            ? $"exports{Path.DirectorySeparatorChar}kaiju_export{extension}"
            : requestedPath;

        if (string.IsNullOrWhiteSpace(Path.GetExtension(normalized)))
        {
            normalized += extension;
        }

        var fullPath = Path.GetFullPath(
            Path.IsPathRooted(normalized)
                ? normalized
                : Path.Combine(_projectRoot, normalized));

        if (!fullPath.StartsWith(_projectRoot, StringComparison.OrdinalIgnoreCase))
        {
            throw new InvalidOperationException("Export paths must remain inside the Kaiju project root.");
        }

        Directory.CreateDirectory(Path.GetDirectoryName(fullPath)!);
        return fullPath;
    }

    private string ResolveInputPath(string requestedPath)
    {
        if (string.IsNullOrWhiteSpace(requestedPath))
        {
            throw new InvalidOperationException("An input path inside the Kaiju project root is required.");
        }

        var fullPath = Path.GetFullPath(
            Path.IsPathRooted(requestedPath)
                ? requestedPath
                : Path.Combine(_projectRoot, requestedPath));

        if (!fullPath.StartsWith(_projectRoot, StringComparison.OrdinalIgnoreCase))
        {
            throw new InvalidOperationException("Input paths must remain inside the Kaiju project root.");
        }

        if (!File.Exists(fullPath))
        {
            throw new FileNotFoundException($"Input file '{fullPath}' does not exist.", fullPath);
        }

        return fullPath;
    }

    private static string LabelOrDefault(string label, string fallback)
    {
        return string.IsNullOrWhiteSpace(label) ? fallback : label;
    }

    private static OwnedImplicit BuildImplicit(ImplicitSpec spec, BBox3 bounds)
    {
        return AdvancedImplicitFactory.CreateFromSpec(spec, bounds);
    }

    private static BBox3 ResolveGyroidBounds(CreateGyroidRequest request)
    {
        if (request.Bounds is not null && request.Bounds.Min is not null && request.Bounds.Max is not null)
        {
            return request.Bounds.ToBBox3();
        }

        if (request.BoxSizeMm > 0)
        {
            var half = request.BoxSizeMm * 0.5f;
            var center = request.Center.ToNumerics();
            return new BBox3(center - new NumericVector3(half, half, half), center + new NumericVector3(half, half, half));
        }

        var radius = request.BoundingRadiusMm > 0 ? request.BoundingRadiusMm : 25f;
        var centerPoint = request.Center.ToNumerics();
        return new BBox3(
            centerPoint - new NumericVector3(radius, radius, radius),
            centerPoint + new NumericVector3(radius, radius, radius));
    }
}

internal sealed record ShapeEntry(string ShapeId, string Label, Voxels Voxels);

internal sealed record MeshSnapshot(float[] Vertices, int[] Faces)
{
    public static MeshSnapshot FromMesh(Mesh mesh)
    {
        var vertices = new float[mesh.nVertexCount() * 3];
        for (var index = 0; index < mesh.nVertexCount(); index++)
        {
            var vertex = mesh.vecVertexAt(index);
            var offset = index * 3;
            vertices[offset] = vertex.X;
            vertices[offset + 1] = vertex.Y;
            vertices[offset + 2] = vertex.Z;
        }

        var faces = new int[mesh.nTriangleCount() * 3];
        for (var index = 0; index < mesh.nTriangleCount(); index++)
        {
            var triangle = mesh.oTriangleAt(index);
            var offset = index * 3;
            faces[offset] = triangle.A;
            faces[offset + 1] = triangle.B;
            faces[offset + 2] = triangle.C;
        }

        return new MeshSnapshot(vertices, faces);
    }

    public MeshSnapshot CreatePreview(int maxTriangles, int maxVertices)
    {
        var triangleCount = Faces.Length / 3;
        var vertexCount = Vertices.Length / 3;

        var triangleLimitActive = maxTriangles > 0 && triangleCount > maxTriangles;
        var vertexLimitActive = maxVertices > 0 && vertexCount > maxVertices;
        if (!triangleLimitActive && !vertexLimitActive)
        {
            return this;
        }

        var targetTriangles = maxTriangles > 0 ? Math.Min(triangleCount, maxTriangles) : triangleCount;
        var stride = Math.Max(1, (int)Math.Ceiling(triangleCount / (double)Math.Max(1, targetTriangles)));
        var vertexMap = new Dictionary<int, int>();
        var previewVertices = new List<float>(Math.Min(vertexCount, Math.Max(1, maxVertices > 0 ? maxVertices : vertexCount)) * 3);
        var previewFaces = new List<int>(targetTriangles * 3);

        for (var triangleIndex = 0; triangleIndex < triangleCount && previewFaces.Count / 3 < targetTriangles; triangleIndex += stride)
        {
            var faceOffset = triangleIndex * 3;
            var a = Faces[faceOffset];
            var b = Faces[faceOffset + 1];
            var c = Faces[faceOffset + 2];
            if (!IsValidVertexIndex(a, vertexCount) || !IsValidVertexIndex(b, vertexCount) || !IsValidVertexIndex(c, vertexCount))
            {
                continue;
            }

            var newVertexCount = CountMissingVertices(vertexMap, a, b, c);
            if (maxVertices > 0 && vertexMap.Count + newVertexCount > maxVertices)
            {
                break;
            }

            previewFaces.Add(GetPreviewVertexIndex(a, vertexMap, previewVertices));
            previewFaces.Add(GetPreviewVertexIndex(b, vertexMap, previewVertices));
            previewFaces.Add(GetPreviewVertexIndex(c, vertexMap, previewVertices));
        }

        return previewFaces.Count == 0
            ? this
            : new MeshSnapshot(previewVertices.ToArray(), previewFaces.ToArray());
    }

    private static bool IsValidVertexIndex(int index, int vertexCount)
    {
        return index >= 0 && index < vertexCount;
    }

    private static int CountMissingVertices(Dictionary<int, int> vertexMap, int a, int b, int c)
    {
        var missing = 0;
        if (!vertexMap.ContainsKey(a))
        {
            missing++;
        }

        if (b != a && !vertexMap.ContainsKey(b))
        {
            missing++;
        }

        if (c != a && c != b && !vertexMap.ContainsKey(c))
        {
            missing++;
        }

        return missing;
    }

    private int GetPreviewVertexIndex(int sourceIndex, Dictionary<int, int> vertexMap, List<float> previewVertices)
    {
        if (vertexMap.TryGetValue(sourceIndex, out var previewIndex))
        {
            return previewIndex;
        }

        previewIndex = vertexMap.Count;
        vertexMap[sourceIndex] = previewIndex;

        var sourceOffset = sourceIndex * 3;
        previewVertices.Add(Vertices[sourceOffset]);
        previewVertices.Add(Vertices[sourceOffset + 1]);
        previewVertices.Add(Vertices[sourceOffset + 2]);

        return previewIndex;
    }
}

internal sealed record ShapePropertiesSnapshot(float VolumeCubicMm, BBox3 Bounds);

internal sealed record ShapeSnapshot(string ShapeId, string Label, MeshSnapshot Mesh, ShapePropertiesSnapshot Properties);

internal sealed record ExportSnapshot(string ShapeId, string Format, string Path);

internal sealed record PropertiesSnapshot(string ShapeId, ShapePropertiesSnapshot Properties);

internal sealed record RayCastSnapshot(string ShapeId, bool Hit, NumericVector3 Point, NumericVector3 Normal);

internal static class ProtoMappers
{
    private static readonly int GrpcPreviewTriangleLimit = ResolvePositiveIntEnv("KAIJU_GRPC_PREVIEW_TRIANGLE_LIMIT", 250_000);
    private static readonly int GrpcPreviewVertexLimit = ResolvePositiveIntEnv("KAIJU_GRPC_PREVIEW_VERTEX_LIMIT", 350_000);

    public static ShapeReply ToProto(this ShapeSnapshot snapshot)
    {
        var reply = new ShapeReply
        {
            ShapeId = snapshot.ShapeId,
            Label = snapshot.Label,
            Mesh = snapshot.Mesh.ToProto(),
            Properties = snapshot.Properties.ToProto(),
        };

        return reply;
    }

    public static MeshData ToProto(this MeshSnapshot snapshot)
    {
        var preview = snapshot.CreatePreview(GrpcPreviewTriangleLimit, GrpcPreviewVertexLimit);
        var mesh = new MeshData();
        mesh.Vertices.Add(preview.Vertices);
        mesh.Faces.Add(preview.Faces);
        return mesh;
    }

    private static int ResolvePositiveIntEnv(string name, int fallback)
    {
        var raw = Environment.GetEnvironmentVariable(name);
        return int.TryParse(raw, out var parsed) && parsed > 0 ? parsed : fallback;
    }

    public static ShapeProperties ToProto(this ShapePropertiesSnapshot snapshot)
    {
        return new ShapeProperties
        {
            VolumeCubicMm = snapshot.VolumeCubicMm,
            Bounds = snapshot.Bounds.ToProto(),
        };
    }

    public static PropertiesReply ToProto(this PropertiesSnapshot snapshot)
    {
        return new PropertiesReply
        {
            ShapeId = snapshot.ShapeId,
            Properties = snapshot.Properties.ToProto(),
        };
    }

    public static ExportReply ToProto(this ExportSnapshot snapshot)
    {
        return new ExportReply
        {
            ShapeId = snapshot.ShapeId,
            Format = snapshot.Format,
            Path = snapshot.Path,
        };
    }

    public static RayCastReply ToProto(this RayCastSnapshot snapshot)
    {
        return new RayCastReply
        {
            ShapeId = snapshot.ShapeId,
            Hit = snapshot.Hit,
            Point = snapshot.Point.ToProto(),
            Normal = snapshot.Normal.ToProto(),
        };
    }

    public static Bounds ToProto(this BBox3 bounds)
    {
        return new Bounds
        {
            Min = bounds.vecMin.ToProto(),
            Max = bounds.vecMax.ToProto(),
        };
    }

    public static NumericVector3 ToNumerics(this Kaiju.Proto.Vector3 vector)
    {
        return vector is null
            ? NumericVector3.Zero
            : new NumericVector3(vector.X, vector.Y, vector.Z);
    }

    public static Kaiju.Proto.Vector3 ToProto(this NumericVector3 vector)
    {
        return new Kaiju.Proto.Vector3
        {
            X = vector.X,
            Y = vector.Y,
            Z = vector.Z,
        };
    }

    public static BBox3 ToBBox3(this Bounds bounds)
    {
        return new BBox3(bounds.Min.ToNumerics(), bounds.Max.ToNumerics());
    }
}
