using System.Text.Json;

namespace Kaiju.Server;

public sealed record AdjointVoxelSample(float X, float Y, float Z, float Sensitivity, float Density);

public sealed class AdjointField
{
    public string Objective { get; init; } = "compliance";
    public float TargetVolumeFraction { get; init; } = 0.35f;
    public List<AdjointVoxelSample> Samples { get; init; } = new();

    public float AverageSensitivity => Samples.Count == 0 ? 0f : Samples.Average(sample => sample.Sensitivity);

    public float AverageDensity => Samples.Count == 0 ? 0f : Samples.Average(sample => sample.Density);

    public static AdjointField FromJson(string json)
    {
        return JsonSerializer.Deserialize<AdjointField>(json, new JsonSerializerOptions
        {
            PropertyNameCaseInsensitive = true,
        }) ?? new AdjointField();
    }

    public string ToJson()
    {
        return JsonSerializer.Serialize(this, new JsonSerializerOptions { WriteIndented = true });
    }

    public IReadOnlyList<AdjointVoxelSample> SelectKeepVoxels(float cutoff)
    {
        return Samples.Where(sample => sample.Sensitivity >= cutoff || sample.Density >= TargetVolumeFraction).ToList();
    }
}
