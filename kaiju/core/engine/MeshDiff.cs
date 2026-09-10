namespace Kaiju.Server;

public sealed record MeshDiffSummary(int VertexDelta, int FaceDelta, float MassDeltaPercent, float StiffnessDeltaPercent, IReadOnlyList<string> ChangedRegions);

public static class MeshDiff
{
    public static MeshDiffSummary Compare(
        int previousVertices,
        int nextVertices,
        int previousFaces,
        int nextFaces,
        float previousMassKg,
        float nextMassKg,
        float previousStiffness,
        float nextStiffness)
    {
        var massDelta = previousMassKg == 0f ? 0f : (nextMassKg - previousMassKg) / previousMassKg * 100f;
        var stiffnessDelta = previousStiffness == 0f ? 0f : (nextStiffness - previousStiffness) / previousStiffness * 100f;
        var regions = new List<string>();
        if (nextVertices != previousVertices)
        {
            regions.Add("topology");
        }
        if (MathF.Abs(massDelta) > 0.1f)
        {
            regions.Add("mass_distribution");
        }
        if (MathF.Abs(stiffnessDelta) > 0.1f)
        {
            regions.Add("load_path");
        }
        return new MeshDiffSummary(nextVertices - previousVertices, nextFaces - previousFaces, massDelta, stiffnessDelta, regions);
    }
}
