namespace Kaiju.Server;

public sealed record MaterialRegion(string RegionId, string MaterialKey, float VolumeCm3, string ShapeId);

public sealed class MultiMaterialStore
{
    private readonly Dictionary<string, MaterialRegion> _regions = new(StringComparer.OrdinalIgnoreCase);

    public IReadOnlyList<MaterialRegion> Regions => _regions.Values.OrderBy(region => region.RegionId, StringComparer.OrdinalIgnoreCase).ToList();

    public MaterialRegion Assign(string regionId, string materialKey, float volumeCm3, string shapeId = "")
    {
        regionId = string.IsNullOrWhiteSpace(regionId) ? $"region_{_regions.Count + 1:000}" : regionId.Trim();
        materialKey = string.IsNullOrWhiteSpace(materialKey) ? "aluminum_6061" : materialKey.Trim();
        var region = new MaterialRegion(regionId, materialKey, MathF.Max(volumeCm3, 0f), shapeId ?? string.Empty);
        _regions[regionId] = region;
        return region;
    }

    public IReadOnlyDictionary<string, float> VolumeByMaterial()
    {
        return _regions.Values
            .GroupBy(region => region.MaterialKey, StringComparer.OrdinalIgnoreCase)
            .ToDictionary(group => group.Key, group => group.Sum(region => region.VolumeCm3), StringComparer.OrdinalIgnoreCase);
    }

    public bool Remove(string regionId)
    {
        return _regions.Remove(regionId);
    }
}
