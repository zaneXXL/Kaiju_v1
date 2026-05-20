using System.Numerics;
using PicoGK;
using NumericVector3 = System.Numerics.Vector3;

namespace Kaiju.Server;

public sealed partial class GeometryStore
{
    internal Task<ShapeSnapshot> CreateTpmsAsync(
        TpmsRecipe recipe,
        float boundingRadiusMm,
        float boxSizeMm,
        BBox3? explicitBounds,
        string referenceShapeId,
        string label,
        CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            var fallbackBounds = string.IsNullOrWhiteSpace(referenceShapeId)
                ? (BBox3?)null
                : GetShape(referenceShapeId).Voxels.oCalculateBoundingBox();
            var bounds = ResolveTpmsBounds(recipe.Center, boundingRadiusMm, boxSizeMm, explicitBounds, fallbackBounds);
            using var implicitShape = AdvancedImplicitFactory.CreateTpms(recipe, bounds);

            Voxels result;
            if (!string.IsNullOrWhiteSpace(referenceShapeId))
            {
                result = CloneShape(referenceShapeId);
                result.IntersectImplicit(implicitShape.Shape);
            }
            else
            {
                result = new Voxels(implicitShape.Shape, bounds);
                if (boundingRadiusMm > 0f && explicitBounds is null && boxSizeMm <= 0f)
                {
                    using var sphere = Voxels.voxSphere(recipe.Center, boundingRadiusMm);
                    result.BoolIntersect(sphere);
                }
            }

            return RegisterShape(result, LabelOrDefault(label, "TPMS"));
        }, cancellationToken);
    }

    internal Task<ShapeSnapshot> CreateVolumeLatticeAsync(
        LatticeTopology topology,
        LatticeVolumeType volumeType,
        NumericVector3 center,
        NumericVector3 sizeMm,
        float radiusMm,
        float heightMm,
        float cellSizeMm,
        float beamRadiusMm,
        int nodeCount,
        int seed,
        string label,
        CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            var recipe = new VolumeLatticeRecipe(
                topology,
                volumeType,
                center,
                sizeMm,
                radiusMm,
                heightMm,
                cellSizeMm,
                beamRadiusMm,
                nodeCount,
                seed);
            var voxels = AdvancedLatticeFactory.BuildVolumeLattice(recipe);
            return RegisterShape(voxels, LabelOrDefault(label, "VolumeLattice"));
        }, cancellationToken);
    }

    internal Task<ShapeSnapshot> CreateConformalLatticeAsync(
        string shapeId,
        LatticeTopology topology,
        float cellSizeMm,
        float beamRadiusMm,
        int uCount,
        int vCount,
        int layers,
        float surfaceOffsetMm,
        string label,
        CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            var host = GetShape(shapeId).Voxels;
            var recipe = new ConformalLatticeRecipe(
                topology,
                cellSizeMm,
                beamRadiusMm,
                uCount,
                vCount,
                layers,
                surfaceOffsetMm);
            var voxels = AdvancedLatticeFactory.BuildConformalLattice(host, recipe);
            return RegisterShape(voxels, LabelOrDefault(label, "ConformalLattice"));
        }, cancellationToken);
    }

    internal Task<ShapeSnapshot> CreateVoronoiSphereAsync(
        NumericVector3 center,
        float radiusMm,
        int nodeCount,
        float beamRadiusMm,
        int seed,
        string label,
        CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            var voxels = AdvancedLatticeFactory.BuildVoronoiSphere(center, radiusMm, nodeCount, beamRadiusMm, seed);
            return RegisterShape(voxels, LabelOrDefault(label, "VoronoiSphere"));
        }, cancellationToken);
    }

    internal Task<ShapeSnapshot> CreateVoronoiBoxAsync(
        NumericVector3 center,
        NumericVector3 sizeMm,
        int nodeCount,
        float beamRadiusMm,
        int seed,
        string label,
        CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            var voxels = AdvancedLatticeFactory.BuildVoronoiBox(center, sizeMm, nodeCount, beamRadiusMm, seed);
            return RegisterShape(voxels, LabelOrDefault(label, "VoronoiBox"));
        }, cancellationToken);
    }

    internal Task<ShapeSnapshot> FillVoronoiAsync(
        string shapeId,
        int nodeCount,
        float beamRadiusMm,
        float wallThicknessMm,
        int seed,
        string label,
        CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            var host = GetShape(shapeId).Voxels;
            var voxels = AdvancedLatticeFactory.FillVoronoiHost(host, nodeCount, beamRadiusMm, wallThicknessMm, seed);
            return RegisterShape(voxels, LabelOrDefault(label, "VoronoiFill"));
        }, cancellationToken);
    }

    internal Task<ShapeSnapshot> SmoothBooleanAsync(
        string shapeAId,
        string shapeBId,
        SmoothBooleanOperation operation,
        float blendRadiusMm,
        string label,
        CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            var shapeA = GetShape(shapeAId).Voxels;
            var shapeB = GetShape(shapeBId).Voxels;
            var result = SignedDistanceSampler.CreateSmoothBoolean(shapeA, shapeB, operation, MathF.Max(blendRadiusMm, 0.5f));
            return RegisterShape(result, LabelOrDefault(label, "SmoothBoolean"));
        }, cancellationToken);
    }

    internal Task<ShapeSnapshot> VariableFilletAsync(
        string shapeId,
        float minRadiusMm,
        float maxRadiusMm,
        string mode,
        float wavelengthMm,
        string axis,
        string fieldPath,
        string label,
        CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            var source = GetShape(shapeId).Voxels;
            var fieldDocument = LoadFieldDocument(fieldPath);
            var result = SignedDistanceSampler.ApplyVariableFillet(
                source,
                minRadiusMm,
                maxRadiusMm,
                mode,
                wavelengthMm,
                axis,
                fieldDocument);
            return RegisterShape(result, LabelOrDefault(label, "VariableFillet"));
        }, cancellationToken);
    }

    internal Task<ShapeSnapshot> ModulateVolumeAsync(
        string shapeId,
        VolumetricModulationMode mode,
        float amplitudeMm,
        float wavelengthMm,
        string axis,
        string fieldPath,
        string label,
        CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            var source = GetShape(shapeId).Voxels;
            var fieldDocument = LoadFieldDocument(fieldPath);
            var result = SignedDistanceSampler.ApplyVolumetricModulation(
                source,
                mode,
                amplitudeMm,
                wavelengthMm,
                axis,
                fieldDocument);
            return RegisterShape(result, LabelOrDefault(label, "VolumeModulation"));
        }, cancellationToken);
    }

    private ScalarFieldDocument? LoadFieldDocument(string fieldPath)
    {
        if (string.IsNullOrWhiteSpace(fieldPath))
        {
            return null;
        }

        return _fieldEngine.ImportScalarField(ResolveInputPath(fieldPath));
    }

    private static BBox3 ResolveTpmsBounds(
        NumericVector3 center,
        float boundingRadiusMm,
        float boxSizeMm,
        BBox3? explicitBounds,
        BBox3? fallbackBounds)
    {
        if (explicitBounds.HasValue)
        {
            return explicitBounds.Value;
        }

        if (boxSizeMm > 0f)
        {
            var half = boxSizeMm * 0.5f;
            return new BBox3(
                center - new NumericVector3(half, half, half),
                center + new NumericVector3(half, half, half));
        }

        if (fallbackBounds.HasValue)
        {
            return fallbackBounds.Value;
        }

        var radius = boundingRadiusMm > 0f ? boundingRadiusMm : 25f;
        return new BBox3(
            center - new NumericVector3(radius, radius, radius),
            center + new NumericVector3(radius, radius, radius));
    }
}
