namespace Kaiju.Server;

public readonly record struct KaijuBounds(float MinX, float MinY, float MinZ, float MaxX, float MaxY, float MaxZ)
{
    public float Volume => MathF.Max(MaxX - MinX, 0f) * MathF.Max(MaxY - MinY, 0f) * MathF.Max(MaxZ - MinZ, 0f);
}

public sealed record CollisionPair(string A, string B, float OverlapVolumeMm3, bool Intersects);

public static class CollisionDetector
{
    public static CollisionPair Test(string aId, KaijuBounds a, string bId, KaijuBounds b, float clearanceMm = 0f)
    {
        var overlapX = MathF.Min(a.MaxX + clearanceMm, b.MaxX + clearanceMm) - MathF.Max(a.MinX - clearanceMm, b.MinX - clearanceMm);
        var overlapY = MathF.Min(a.MaxY + clearanceMm, b.MaxY + clearanceMm) - MathF.Max(a.MinY - clearanceMm, b.MinY - clearanceMm);
        var overlapZ = MathF.Min(a.MaxZ + clearanceMm, b.MaxZ + clearanceMm) - MathF.Max(a.MinZ - clearanceMm, b.MinZ - clearanceMm);
        var intersects = overlapX > 0f && overlapY > 0f && overlapZ > 0f;
        var volume = intersects ? overlapX * overlapY * overlapZ : 0f;
        return new CollisionPair(aId, bId, volume, intersects);
    }

    public static IReadOnlyList<CollisionPair> TestAll(IReadOnlyDictionary<string, KaijuBounds> bounds, float clearanceMm = 0f)
    {
        var ids = bounds.Keys.OrderBy(id => id, StringComparer.Ordinal).ToList();
        var pairs = new List<CollisionPair>();
        for (var i = 0; i < ids.Count; i++)
        {
            for (var j = i + 1; j < ids.Count; j++)
            {
                var pair = Test(ids[i], bounds[ids[i]], ids[j], bounds[ids[j]], clearanceMm);
                if (pair.Intersects)
                {
                    pairs.Add(pair);
                }
            }
        }
        return pairs;
    }
}
