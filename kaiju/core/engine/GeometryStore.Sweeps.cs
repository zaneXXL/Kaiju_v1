using PicoGK;
using NumericVector3 = System.Numerics.Vector3;

namespace Kaiju.Server;

public sealed partial class GeometryStore
{
    internal Task<ShapeSnapshot> CreateHelicalSweepAsync(
        NumericVector3 center,
        float profileRadiusMm,
        float helixRadiusMm,
        float pitchMm,
        float heightMm,
        float turns,
        float taperAngleDeg,
        string profileShape,
        float profileWidthMm,
        float profileHeightMm,
        bool roundCap,
        string label,
        CancellationToken cancellationToken = default)
    {
        return WithLockAsync(() =>
        {
            var beamRadius = ResolveProfileRadius(profileRadiusMm, profileShape, profileWidthMm, profileHeightMm);
            var pitch = MathF.Max(MathF.Abs(pitchMm), beamRadius * 2.5f);
            var resolvedTurns = turns > 0f ? turns : 0f;
            var resolvedHeight = heightMm > 0f ? heightMm : 0f;

            if (resolvedTurns <= 0f && resolvedHeight <= 0f)
            {
                resolvedTurns = 5f;
                resolvedHeight = resolvedTurns * pitch;
            }
            else if (resolvedTurns <= 0f)
            {
                resolvedTurns = MathF.Max(resolvedHeight / pitch, 0.25f);
            }
            else if (resolvedHeight <= 0f)
            {
                resolvedHeight = resolvedTurns * pitch;
            }

            var baseRadius = MathF.Max(MathF.Abs(helixRadiusMm), beamRadius * 1.5f);
            var segmentCount = Math.Clamp((int)MathF.Ceiling(resolvedTurns * 48f), 32, 1600);
            var taperRadians = taperAngleDeg * (MathF.PI / 180f);
            var taperSlope = MathF.Tan(taperRadians);
            var minHelixRadius = beamRadius * 1.2f;

            using var lattice = new Lattice();
            NumericVector3? previousPoint = null;

            for (var index = 0; index <= segmentCount; index++)
            {
                var t = index / (float)segmentCount;
                var angle = t * resolvedTurns * 2f * MathF.PI;
                var z = -resolvedHeight * 0.5f + t * resolvedHeight;
                var radialOffset = taperSlope * (z + resolvedHeight * 0.5f);
                var radius = MathF.Max(baseRadius + radialOffset, minHelixRadius);
                var point = center + new NumericVector3(
                    radius * MathF.Cos(angle),
                    radius * MathF.Sin(angle),
                    z);

                if (previousPoint is NumericVector3 start)
                {
                    lattice.AddBeam(start, beamRadius, point, beamRadius, roundCap);
                }
                else if (roundCap)
                {
                    lattice.AddSphere(point, beamRadius);
                }

                previousPoint = point;
            }

            if (roundCap && previousPoint is NumericVector3 end)
            {
                lattice.AddSphere(end, beamRadius);
            }

            var voxels = new Voxels(lattice);
            return RegisterShape(voxels, LabelOrDefault(label, "HelicalSweep"));
        }, cancellationToken);
    }

    private static float ResolveProfileRadius(
        float profileRadiusMm,
        string profileShape,
        float profileWidthMm,
        float profileHeightMm)
    {
        if (string.Equals(profileShape, "rect", StringComparison.OrdinalIgnoreCase) ||
            string.Equals(profileShape, "rectangle", StringComparison.OrdinalIgnoreCase) ||
            string.Equals(profileShape, "square", StringComparison.OrdinalIgnoreCase))
        {
            var width = profileWidthMm > 0f ? profileWidthMm : profileRadiusMm * 2f;
            var height = profileHeightMm > 0f ? profileHeightMm : profileRadiusMm * 2f;
            return MathF.Max(MathF.Max(width, height) * 0.5f, 0.2f);
        }

        return MathF.Max(profileRadiusMm, 0.2f);
    }
}
