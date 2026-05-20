using System.Numerics;
using PicoGK;
using NumericVector3 = System.Numerics.Vector3;

namespace Kaiju.Server;

internal enum SmoothBooleanOperation
{
    Union,
    Subtract,
    Intersect,
}

internal enum VolumetricModulationMode
{
    Sine,
    Ripple,
    Gyroid,
    Checker,
    Field,
}

internal static class SignedDistanceSampler
{
    public static float SampleSignedDistance(Voxels source, NumericVector3 point)
    {
        return SampleSignedDistance(source, source.oCalculateBoundingBox(), point);
    }

    public static float SampleSignedDistance(Voxels source, BBox3 bounds, NumericVector3 point)
    {
        if (!source.bClosestPointOnSurface(point, out var surfacePoint))
        {
            return FallbackSignedDistance(bounds, point);
        }

        var offset = point - surfacePoint;
        var distance = offset.Length();
        if (float.IsNaN(distance) || float.IsInfinity(distance))
        {
            return FallbackSignedDistance(bounds, point);
        }

        var fallback = FallbackSignedDistance(bounds, point);
        var rawNormal = source.vecSurfaceNormal(surfacePoint);
        if (rawNormal.LengthSquared() <= 1e-8f)
        {
            return MathF.CopySign(distance, fallback);
        }

        var normal = Vector3.Normalize(rawNormal);
        if (float.IsNaN(normal.X) || float.IsNaN(normal.Y) || float.IsNaN(normal.Z))
        {
            return MathF.CopySign(distance, fallback);
        }

        var projected = Vector3.Dot(offset, normal);
        if (float.IsNaN(projected) || float.IsInfinity(projected))
        {
            return MathF.CopySign(distance, fallback);
        }

        if (MathF.Abs(projected) <= 1e-4f)
        {
            return MathF.CopySign(distance, fallback);
        }

        return distance * MathF.Sign(projected);
    }

    public static Voxels CreateSmoothBoolean(
        Voxels shapeA,
        Voxels shapeB,
        SmoothBooleanOperation operation,
        float blendRadiusMm)
    {
        var boundsA = shapeA.oCalculateBoundingBox();
        var boundsB = shapeB.oCalculateBoundingBox();
        var bounds = boundsA;
        bounds.Include(boundsB);
        var stride = MathF.Max(Library.fVoxelSizeMM * 4f, 2f);
        bounds.Grow(MathF.Max(blendRadiusMm, stride) + stride);

        return BuildFromDistanceField(
            bounds,
            stride,
            point =>
            {
                var distanceA = SampleSignedDistance(shapeA, boundsA, point);
                var distanceB = SampleSignedDistance(shapeB, boundsB, point);
                return operation switch
                {
                    SmoothBooleanOperation.Union => SmoothMin(distanceA, distanceB, blendRadiusMm),
                    SmoothBooleanOperation.Subtract => SmoothMax(distanceA, -distanceB, blendRadiusMm),
                    SmoothBooleanOperation.Intersect => SmoothMax(distanceA, distanceB, blendRadiusMm),
                    _ => throw new InvalidOperationException($"Unsupported smooth boolean '{operation}'."),
                };
            });
    }

    public static Voxels ApplyVariableFillet(
        Voxels source,
        float minRadiusMm,
        float maxRadiusMm,
        string mode,
        float wavelengthMm,
        string axis,
        ScalarFieldDocument? fieldDocument)
    {
        var stride = MathF.Max(Library.fVoxelSizeMM * 4f, 2f);
        var sourceBounds = source.oCalculateBoundingBox();
        var bounds = sourceBounds;
        bounds.Grow(MathF.Max(maxRadiusMm, stride) + stride);
        var safeMin = MathF.Max(MathF.Min(minRadiusMm, maxRadiusMm), 0.25f);
        var safeMax = MathF.Max(MathF.Max(minRadiusMm, maxRadiusMm), safeMin + 0.05f);

        var result = BuildFromDistanceField(
            bounds,
            stride,
            point =>
            {
                var baseDistance = SampleSignedDistance(source, sourceBounds, point);
                var normalized = EvaluateNormalizedField(point, bounds, mode, wavelengthMm, axis, fieldDocument);
                var localRadius = Lerp(safeMin, safeMax, normalized);
                var influence = Math.Clamp(1f - MathF.Abs(baseDistance) / MathF.Max(localRadius * 2.4f, 0.25f), 0f, 1f);
                return baseDistance - localRadius * 0.45f * influence;
            });
        result.Smoothen(MathF.Max(safeMin * 0.12f, 0.1f));
        return result;
    }

    public static Voxels ApplyVolumetricModulation(
        Voxels source,
        VolumetricModulationMode mode,
        float amplitudeMm,
        float wavelengthMm,
        string axis,
        ScalarFieldDocument? fieldDocument)
    {
        var stride = MathF.Max(Library.fVoxelSizeMM * 4f, 2f);
        var sourceBounds = source.oCalculateBoundingBox();
        var bounds = sourceBounds;
        bounds.Grow(MathF.Abs(amplitudeMm) + stride);

        return BuildFromDistanceField(
            bounds,
            stride,
            point =>
            {
                var baseDistance = SampleSignedDistance(source, sourceBounds, point);
                var modulation = EvaluateModulation(point, bounds, mode, wavelengthMm, axis, fieldDocument);
                return baseDistance - amplitudeMm * modulation;
            });
    }

    private static Voxels BuildFromDistanceField(
        BBox3 bounds,
        float samplingStrideMm,
        Func<NumericVector3, float> distanceSampler)
    {
        using var field = new ScalarField();

        for (var z = bounds.vecMin.Z; z <= bounds.vecMax.Z + 0.001f; z += samplingStrideMm)
        {
            for (var y = bounds.vecMin.Y; y <= bounds.vecMax.Y + 0.001f; y += samplingStrideMm)
            {
                for (var x = bounds.vecMin.X; x <= bounds.vecMax.X + 0.001f; x += samplingStrideMm)
                {
                    var point = new NumericVector3(x, y, z);
                    var signedDistance = distanceSampler(point);
                    field.SetValue(point, signedDistance / Library.fVoxelSizeMM);
                }
            }
        }

        return new Voxels(field);
    }

    private static float SmoothMin(float a, float b, float radiusMm)
    {
        var radius = MathF.Max(radiusMm, Library.fVoxelSizeMM * 1.5f);
        var h = Math.Clamp(0.5f + 0.5f * (b - a) / radius, 0f, 1f);
        return Lerp(b, a, h) - radius * h * (1f - h);
    }

    private static float SmoothMax(float a, float b, float radiusMm)
    {
        return -SmoothMin(-a, -b, radiusMm);
    }

    private static float EvaluateModulation(
        NumericVector3 point,
        BBox3 bounds,
        VolumetricModulationMode mode,
        float wavelengthMm,
        string axis,
        ScalarFieldDocument? fieldDocument)
    {
        return mode switch
        {
            VolumetricModulationMode.Sine => AxisWave(point, bounds, wavelengthMm, axis),
            VolumetricModulationMode.Ripple => MathF.Sin(
                Vector3.Distance(point, bounds.vecCenter()) * (2f * MathF.PI / MathF.Max(wavelengthMm, 4f))),
            VolumetricModulationMode.Gyroid => 0.5f * (
                MathF.Sin(point.X * (2f * MathF.PI / MathF.Max(wavelengthMm, 4f))) * MathF.Cos(point.Y * (2f * MathF.PI / MathF.Max(wavelengthMm, 4f)))
                + MathF.Sin(point.Y * (2f * MathF.PI / MathF.Max(wavelengthMm, 4f))) * MathF.Cos(point.Z * (2f * MathF.PI / MathF.Max(wavelengthMm, 4f)))
                + MathF.Sin(point.Z * (2f * MathF.PI / MathF.Max(wavelengthMm, 4f))) * MathF.Cos(point.X * (2f * MathF.PI / MathF.Max(wavelengthMm, 4f)))),
            VolumetricModulationMode.Checker => MathF.Sin(point.X * (2f * MathF.PI / MathF.Max(wavelengthMm, 4f)))
                                                * MathF.Sin(point.Y * (2f * MathF.PI / MathF.Max(wavelengthMm, 4f)))
                                                * MathF.Sin(point.Z * (2f * MathF.PI / MathF.Max(wavelengthMm, 4f))),
            VolumetricModulationMode.Field => SampleField(fieldDocument, point),
            _ => 0f,
        };
    }

    private static float EvaluateNormalizedField(
        NumericVector3 point,
        BBox3 bounds,
        string mode,
        float wavelengthMm,
        string axis,
        ScalarFieldDocument? fieldDocument)
    {
        var normalizedMode = mode.Trim().ToLowerInvariant();
        return normalizedMode switch
        {
            "field" => 0.5f * (SampleField(fieldDocument, point) + 1f),
            "radial" => Math.Clamp(Vector3.Distance(point, bounds.vecCenter()) / MathF.Max(bounds.vecSize().Length() * 0.5f, 1f), 0f, 1f),
            "axial_x" => Normalize(point.X, bounds.vecMin.X, bounds.vecMax.X),
            "axial_y" => Normalize(point.Y, bounds.vecMin.Y, bounds.vecMax.Y),
            "axial_z" => Normalize(point.Z, bounds.vecMin.Z, bounds.vecMax.Z),
            "checker" => 0.5f * (EvaluateModulation(point, bounds, VolumetricModulationMode.Checker, wavelengthMm, axis, fieldDocument) + 1f),
            _ => 0.5f * (AxisWave(point, bounds, wavelengthMm, axis) + 1f),
        };
    }

    private static float AxisWave(NumericVector3 point, BBox3 bounds, float wavelengthMm, string axis)
    {
        var frequency = 2f * MathF.PI / MathF.Max(wavelengthMm, 4f);
        var normalizedAxis = axis.Trim().ToLowerInvariant();
        return normalizedAxis switch
        {
            "x" => MathF.Sin((point.X - bounds.vecCenter().X) * frequency),
            "y" => MathF.Sin((point.Y - bounds.vecCenter().Y) * frequency),
            "z" => MathF.Sin((point.Z - bounds.vecCenter().Z) * frequency),
            "xy" => 0.5f * (
                MathF.Sin((point.X - bounds.vecCenter().X) * frequency)
                + MathF.Sin((point.Y - bounds.vecCenter().Y) * frequency)),
            "yz" => 0.5f * (
                MathF.Sin((point.Y - bounds.vecCenter().Y) * frequency)
                + MathF.Sin((point.Z - bounds.vecCenter().Z) * frequency)),
            "xz" => 0.5f * (
                MathF.Sin((point.X - bounds.vecCenter().X) * frequency)
                + MathF.Sin((point.Z - bounds.vecCenter().Z) * frequency)),
            _ => (
                MathF.Sin((point.X - bounds.vecCenter().X) * frequency)
                + MathF.Sin((point.Y - bounds.vecCenter().Y) * frequency)
                + MathF.Sin((point.Z - bounds.vecCenter().Z) * frequency)) / 3f,
        };
    }

    private static float SampleField(ScalarFieldDocument? document, NumericVector3 point)
    {
        if (document is null || document.Samples.Count == 0)
        {
            return 0f;
        }

        var weightedSum = 0f;
        var totalWeight = 0f;
        var nearestDistance = float.MaxValue;
        var nearestValue = 0f;

        foreach (var sample in document.Samples)
        {
            var distance = Vector3.Distance(sample.ToVector(), point);
            var normalized = sample.NormalizedValue(document.MinValue, document.MaxValue);
            if (distance < nearestDistance)
            {
                nearestDistance = distance;
                nearestValue = normalized;
            }

            var weight = 1f / MathF.Max(distance * distance, 0.25f);
            weightedSum += normalized * weight;
            totalWeight += weight;
        }

        var value = totalWeight > 0f ? weightedSum / totalWeight : nearestValue;
        return Math.Clamp(value * 2f - 1f, -1f, 1f);
    }

    private static float Normalize(float value, float minValue, float maxValue)
    {
        var span = maxValue - minValue;
        return span <= 1e-5f ? 0f : Math.Clamp((value - minValue) / span, 0f, 1f);
    }

    private static float Lerp(float a, float b, float t)
    {
        return a + (b - a) * t;
    }

    private static float FallbackSignedDistance(BBox3 bounds, NumericVector3 point)
    {
        var outsideX = MathF.Max(bounds.vecMin.X - point.X, MathF.Max(0f, point.X - bounds.vecMax.X));
        var outsideY = MathF.Max(bounds.vecMin.Y - point.Y, MathF.Max(0f, point.Y - bounds.vecMax.Y));
        var outsideZ = MathF.Max(bounds.vecMin.Z - point.Z, MathF.Max(0f, point.Z - bounds.vecMax.Z));
        var outsideDistance = new NumericVector3(outsideX, outsideY, outsideZ).Length();
        if (outsideDistance > 0f)
        {
            return outsideDistance;
        }

        var minFaceDistance = MathF.Min(
            MathF.Min(point.X - bounds.vecMin.X, bounds.vecMax.X - point.X),
            MathF.Min(
                MathF.Min(point.Y - bounds.vecMin.Y, bounds.vecMax.Y - point.Y),
                MathF.Min(point.Z - bounds.vecMin.Z, bounds.vecMax.Z - point.Z)));
        return -MathF.Max(minFaceDistance, Library.fVoxelSizeMM);
    }
}
