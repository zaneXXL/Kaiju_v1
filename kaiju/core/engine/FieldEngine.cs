using System.Text.Json;
using PicoGK;
using NumericVector3 = System.Numerics.Vector3;

namespace Kaiju.Server;

public sealed class FieldEngine
{
    public Voxels ApplyFieldDrivenShell(
        Voxels source,
        string fieldPath,
        float minThicknessMm,
        float maxThicknessMm,
        float threshold,
        float influenceRadiusMm,
        int sampleLimit)
    {
        var field = ImportScalarField(fieldPath);
        var samples = SelectHighValueSamples(field, sampleLimit, threshold);
        var result = new Voxels(source);
        var baseOffset = MathF.Max(minThicknessMm * 0.18f, 0.15f);
        result.Offset(baseOffset);

        foreach (var sample in samples)
        {
            var normalized = Normalize(sample.Value, field.MinValue, field.MaxValue);
            var radius = Ramp(normalized, MathF.Max(influenceRadiusMm * 0.35f, 1.0f), MathF.Max(influenceRadiusMm, 2.0f));
            using var reinforcement = Voxels.voxSphere(sample.ToVector(), radius);
            result.BoolAdd(reinforcement);
        }

        result.Smoothen(MathF.Max(minThicknessMm * 0.2f, 0.25f));
        return result;
    }

    public Voxels ApplyFieldDrivenLattice(
        Voxels source,
        string fieldPath,
        float minBeamRadiusMm,
        float maxBeamRadiusMm,
        float cellSizeMm,
        float threshold,
        int sampleLimit)
    {
        var field = ImportScalarField(fieldPath);
        var samples = SelectHighValueSamples(field, sampleLimit, threshold);
        using var lattice = new Lattice();

        foreach (var sample in samples)
        {
            var normalized = Normalize(sample.Value, field.MinValue, field.MaxValue);
            var radius = Ramp(normalized, MathF.Max(minBeamRadiusMm, 0.6f), MathF.Max(maxBeamRadiusMm, minBeamRadiusMm + 0.1f));
            lattice.AddSphere(sample.ToVector(), radius * 1.15f);
        }

        for (var index = 0; index < samples.Count; index++)
        {
            var current = samples[index];
            var neighbors = samples
                .Where((_, neighborIndex) => neighborIndex != index)
                .Select(sample => new
                {
                    Sample = sample,
                    Distance = NumericVector3.Distance(current.ToVector(), sample.ToVector()),
                })
                .Where(item => item.Distance <= MathF.Max(cellSizeMm * 1.75f, 4.0f))
                .OrderBy(item => item.Distance)
                .Take(3);

            foreach (var neighbor in neighbors)
            {
                var averageValue = 0.5f * (current.Value + neighbor.Sample.Value);
                var normalized = Normalize(averageValue, field.MinValue, field.MaxValue);
                var radius = Ramp(normalized, MathF.Max(minBeamRadiusMm, 0.6f), MathF.Max(maxBeamRadiusMm, minBeamRadiusMm + 0.1f));
                lattice.AddBeam(current.ToVector(), radius, neighbor.Sample.ToVector(), radius, true);
            }
        }

        using var latticeVoxels = new Voxels(lattice);
        latticeVoxels.BoolIntersect(source);
        var result = new Voxels(source);
        result.BoolAdd(latticeVoxels);
        result.Smoothen(MathF.Max(minBeamRadiusMm * 0.15f, 0.15f));
        return result;
    }

    public ScalarFieldDocument ImportScalarField(string path)
    {
        var json = File.ReadAllText(path);
        var payload = JsonSerializer.Deserialize<ScalarFieldDocument>(json, new JsonSerializerOptions
        {
            PropertyNameCaseInsensitive = true,
        });

        if (payload is null || payload.Samples.Count == 0)
        {
            throw new InvalidOperationException($"Scalar field '{path}' did not contain any samples.");
        }

        return payload;
    }

    public float DistanceToBoundsSurface(NumericVector3 point, BBox3 bounds)
    {
        var dx = MathF.Min(MathF.Abs(point.X - bounds.vecMin.X), MathF.Abs(bounds.vecMax.X - point.X));
        var dy = MathF.Min(MathF.Abs(point.Y - bounds.vecMin.Y), MathF.Abs(bounds.vecMax.Y - point.Y));
        var dz = MathF.Min(MathF.Abs(point.Z - bounds.vecMin.Z), MathF.Abs(bounds.vecMax.Z - point.Z));
        return MathF.Min(dx, MathF.Min(dy, dz));
    }

    public float Ramp(float value, float minValue, float maxValue)
    {
        return minValue + Math.Clamp(value, 0f, 1f) * (maxValue - minValue);
    }

    private static List<ScalarFieldSample> SelectHighValueSamples(
        ScalarFieldDocument field,
        int sampleLimit,
        float threshold)
    {
        var minValue = field.MinValue;
        var maxValue = field.MaxValue;
        var selected = new List<ScalarFieldSample>();
        var spacing = MathF.Max(1.0f, EstimateSpacing(field.Samples));

        foreach (var sample in field.Samples
                     .OrderByDescending(item => item.NormalizedValue(minValue, maxValue))
                     .ThenByDescending(item => item.Value))
        {
            if (sample.NormalizedValue(minValue, maxValue) < threshold)
            {
                continue;
            }

            if (selected.Any(existing => NumericVector3.Distance(existing.ToVector(), sample.ToVector()) < spacing))
            {
                continue;
            }

            selected.Add(sample);
            if (selected.Count >= sampleLimit)
            {
                break;
            }
        }

        if (selected.Count == 0)
        {
            selected.AddRange(field.Samples
                .OrderByDescending(item => item.NormalizedValue(minValue, maxValue))
                .Take(Math.Max(1, Math.Min(sampleLimit, 6))));
        }

        return selected;
    }

    private static float EstimateSpacing(IReadOnlyList<ScalarFieldSample> samples)
    {
        if (samples.Count < 2)
        {
            return 2.0f;
        }

        var distances = new List<float>();
        var sampleCap = Math.Min(samples.Count, 24);
        for (var index = 0; index < sampleCap; index++)
        {
            var current = samples[index];
            var nearest = float.MaxValue;
            for (var inner = 0; inner < sampleCap; inner++)
            {
                if (inner == index)
                {
                    continue;
                }

                nearest = MathF.Min(nearest, NumericVector3.Distance(current.ToVector(), samples[inner].ToVector()));
            }

            if (nearest < float.MaxValue)
            {
                distances.Add(nearest);
            }
        }

        return distances.Count == 0 ? 2.0f : MathF.Max(distances.Average() * 0.6f, 1.0f);
    }

    private static float Normalize(float value, float minimum, float maximum)
    {
        var span = maximum - minimum;
        return span <= 1e-6f ? 0f : Math.Clamp((value - minimum) / span, 0f, 1f);
    }
}

public sealed class ScalarFieldDocument
{
    public string Name { get; set; } = string.Empty;
    public string FieldType { get; set; } = string.Empty;
    public float MinValue { get; set; }
    public float MaxValue { get; set; }
    public List<ScalarFieldSample> Samples { get; set; } = [];
}

public sealed class ScalarFieldSample
{
    public ScalarFieldPoint Position { get; set; } = new();
    public float Value { get; set; }
    public float Normalized { get; set; }

    public NumericVector3 ToVector() => new(Position.X, Position.Y, Position.Z);

    public float NormalizedValue(float minimum, float maximum)
    {
        if (Normalized > 0f)
        {
            return Normalized;
        }

        var span = maximum - minimum;
        return span <= 1e-6f ? 0f : Math.Clamp((Value - minimum) / span, 0f, 1f);
    }
}

public sealed class ScalarFieldPoint
{
    public float X { get; set; }
    public float Y { get; set; }
    public float Z { get; set; }
}
