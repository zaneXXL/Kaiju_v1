namespace Kaiju.Server;

public sealed record SectionProperties(float AreaMm2, float CentroidXmm, float CentroidYmm, float IxxMm4, float IyyMm4, float SectionModulusXmm3, float SectionModulusYmm3);

public static class SectionAnalyzer
{
    public static SectionProperties Rectangle(float widthMm, float heightMm)
    {
        widthMm = MathF.Max(widthMm, 0.001f);
        heightMm = MathF.Max(heightMm, 0.001f);
        var area = widthMm * heightMm;
        var ixx = widthMm * MathF.Pow(heightMm, 3f) / 12f;
        var iyy = heightMm * MathF.Pow(widthMm, 3f) / 12f;
        return new SectionProperties(area, widthMm / 2f, heightMm / 2f, ixx, iyy, ixx / (heightMm / 2f), iyy / (widthMm / 2f));
    }

    public static SectionProperties Tube(float outerRadiusMm, float innerRadiusMm)
    {
        outerRadiusMm = MathF.Max(outerRadiusMm, 0.001f);
        innerRadiusMm = MathF.Max(0f, MathF.Min(innerRadiusMm, outerRadiusMm - 0.001f));
        var area = MathF.PI * (outerRadiusMm * outerRadiusMm - innerRadiusMm * innerRadiusMm);
        var inertia = MathF.PI * (MathF.Pow(outerRadiusMm, 4f) - MathF.Pow(innerRadiusMm, 4f)) / 4f;
        return new SectionProperties(area, 0f, 0f, inertia, inertia, inertia / outerRadiusMm, inertia / outerRadiusMm);
    }
}
