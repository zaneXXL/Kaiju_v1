using System.Numerics;
using Kaiju.Proto;
using Leap71.ShapeKernel;
using PicoGK;
using NumericVector3 = System.Numerics.Vector3;

namespace Kaiju.Server;

internal enum TpmsPattern
{
    Gyroid,
    SchwarzP,
    SchwarzD,
    Diamond,
    Lidinoid,
    Neovius,
    Iwp,
    Frd,
}

internal enum TpmsVariant
{
    Walled,
    Solid,
}

internal enum TpmsCellSizeMode
{
    None,
    AxialX,
    AxialY,
    AxialZ,
    Radial,
}

internal sealed record TpmsRecipe(
    TpmsPattern Pattern,
    float CellSizeMm,
    float WallThicknessMm,
    float IsoLevel,
    TpmsVariant Variant,
    TpmsCellSizeMode CellSizeMode,
    float MinCellSizeMm,
    float MaxCellSizeMm,
    NumericVector3 Center);

internal sealed class OwnedImplicit : IDisposable
{
    private readonly IDisposable? _owned;

    public OwnedImplicit(IImplicit shape)
    {
        Shape = shape;
        _owned = shape as IDisposable;
    }

    public IImplicit Shape { get; }

    public void Dispose()
    {
        _owned?.Dispose();
    }
}

internal static class AdvancedImplicitFactory
{
    public static OwnedImplicit CreateFromSpec(ImplicitSpec spec, BBox3 bounds)
    {
        return spec.Kind switch
        {
            ImplicitKind.Gyroid => CreateGyroidOrTpms(spec, bounds, TpmsPattern.Gyroid),
            ImplicitKind.SchwarzP => CreateTpms(ToRecipe(spec, TpmsPattern.SchwarzP), bounds),
            ImplicitKind.SchwarzD => CreateTpms(ToRecipe(spec, TpmsPattern.SchwarzD), bounds),
            ImplicitKind.Diamond => CreateTpms(ToRecipe(spec, TpmsPattern.Diamond), bounds),
            ImplicitKind.Lidinoid => CreateTpms(ToRecipe(spec, TpmsPattern.Lidinoid), bounds),
            ImplicitKind.Neovius => CreateTpms(ToRecipe(spec, TpmsPattern.Neovius), bounds),
            ImplicitKind.Iwp => CreateTpms(ToRecipe(spec, TpmsPattern.Iwp), bounds),
            ImplicitKind.Frd => CreateTpms(ToRecipe(spec, TpmsPattern.Frd), bounds),
            ImplicitKind.Sphere => new OwnedImplicit(new ImplicitSphere(
                spec.Center.ToNumerics(),
                spec.RadiusMm > 0 ? spec.RadiusMm : 10f)),
            ImplicitKind.SuperEllipsoid => new OwnedImplicit(new ImplicitSuperEllipsoid(
                spec.Center.ToNumerics(),
                spec.AxisXMm > 0 ? spec.AxisXMm : 10f,
                spec.AxisYMm > 0 ? spec.AxisYMm : 10f,
                spec.AxisZMm > 0 ? spec.AxisZMm : 10f,
                spec.Epsilon1 > 0 ? spec.Epsilon1 : 1f,
                spec.Epsilon2 > 0 ? spec.Epsilon2 : 1f)),
            _ => throw new InvalidOperationException($"Unsupported implicit kind '{spec.Kind}'."),
        };
    }

    public static OwnedImplicit CreateTpms(TpmsRecipe recipe, BBox3 bounds)
    {
        ScalarField? field = null;
        var minCell = recipe.MinCellSizeMm > 0 ? recipe.MinCellSizeMm : recipe.CellSizeMm;
        var maxCell = recipe.MaxCellSizeMm > 0 ? recipe.MaxCellSizeMm : recipe.CellSizeMm;
        if (recipe.CellSizeMode != TpmsCellSizeMode.None && MathF.Abs(maxCell - minCell) > 0.05f)
        {
            field = CellSizeFieldBuilder.Build(bounds, recipe.Center, recipe.CellSizeMode, minCell, maxCell);
        }

        return new OwnedImplicit(new TpmsImplicit(recipe, field));
    }

    private static OwnedImplicit CreateGyroidOrTpms(ImplicitSpec spec, BBox3 bounds, TpmsPattern pattern)
    {
        var requiresField = spec.VariableCellMode != VariableCellMode.Unspecified &&
                            spec.VariableCellMode != VariableCellMode.None &&
                            MathF.Abs(spec.MaxUnitSizeMm - spec.MinUnitSizeMm) > 0.05f;
        var solidVariant = spec.Solid || spec.WallThicknessMm <= 0f;
        var usesAdvancedVariant = requiresField || solidVariant || MathF.Abs(spec.IsoLevel) > 1e-4f;

        if (!usesAdvancedVariant)
        {
            return new OwnedImplicit(new ImplicitGyroid(
                spec.UnitSizeMm > 0 ? spec.UnitSizeMm : 12f,
                ImplicitGyroid.fGetThicknessRatio(
                    spec.WallThicknessMm > 0 ? spec.WallThicknessMm : 2f,
                    spec.UnitSizeMm > 0 ? spec.UnitSizeMm : 12f)));
        }

        return CreateTpms(ToRecipe(spec, pattern), bounds);
    }

    private static TpmsRecipe ToRecipe(ImplicitSpec spec, TpmsPattern pattern)
    {
        return new TpmsRecipe(
            pattern,
            spec.UnitSizeMm > 0 ? spec.UnitSizeMm : 12f,
            spec.WallThicknessMm > 0 ? spec.WallThicknessMm : 2f,
            spec.IsoLevel,
            spec.Solid ? TpmsVariant.Solid : TpmsVariant.Walled,
            spec.VariableCellMode.ToTpmsCellSizeMode(),
            spec.MinUnitSizeMm > 0 ? spec.MinUnitSizeMm : spec.UnitSizeMm,
            spec.MaxUnitSizeMm > 0 ? spec.MaxUnitSizeMm : spec.UnitSizeMm,
            spec.Center.ToNumerics());
    }
}

internal sealed class TpmsImplicit : IImplicit, IDisposable
{
    private readonly TpmsRecipe _recipe;
    private readonly ScalarField? _cellSizeField;

    public TpmsImplicit(TpmsRecipe recipe, ScalarField? cellSizeField)
    {
        _recipe = recipe;
        _cellSizeField = cellSizeField;
    }

    public float fSignedDistance(in NumericVector3 vecPt)
    {
        var unitSizeMm = ResolveUnitSize(vecPt);
        var omega = (2f * MathF.PI) / MathF.Max(unitSizeMm, 1f);
        var local = (vecPt - _recipe.Center) * omega;
        var baseValue = Evaluate(local.X, local.Y, local.Z) - _recipe.IsoLevel;

        if (_recipe.Variant == TpmsVariant.Solid)
        {
            return baseValue;
        }

        var wallThicknessMm = _recipe.WallThicknessMm > 0 ? _recipe.WallThicknessMm : 1.8f;
        var band = MathF.Max(0.05f, 4.25f * wallThicknessMm / MathF.Max(unitSizeMm, 1f));
        return MathF.Abs(baseValue) - band;
    }

    public void Dispose()
    {
        _cellSizeField?.Dispose();
    }

    private float ResolveUnitSize(NumericVector3 point)
    {
        if (_cellSizeField is null)
        {
            return MathF.Max(_recipe.CellSizeMm, 1f);
        }

        var sampled = _cellSizeField.fSignedDistance(point);
        if (sampled <= 0.05f || float.IsNaN(sampled) || float.IsInfinity(sampled))
        {
            return MathF.Max(_recipe.CellSizeMm, 1f);
        }

        return MathF.Max(sampled, 1f);
    }

    private float Evaluate(float x, float y, float z)
    {
        return _recipe.Pattern switch
        {
            TpmsPattern.Gyroid => MathF.Sin(x) * MathF.Cos(y)
                                  + MathF.Sin(y) * MathF.Cos(z)
                                  + MathF.Sin(z) * MathF.Cos(x),
            TpmsPattern.SchwarzP => MathF.Cos(x) + MathF.Cos(y) + MathF.Cos(z),
            TpmsPattern.SchwarzD => MathF.Sin(x) * MathF.Sin(y) * MathF.Sin(z)
                                    + MathF.Sin(x) * MathF.Cos(y) * MathF.Cos(z)
                                    + MathF.Cos(x) * MathF.Sin(y) * MathF.Cos(z)
                                    + MathF.Cos(x) * MathF.Cos(y) * MathF.Sin(z),
            TpmsPattern.Diamond => MathF.Cos(x) * MathF.Cos(y) * MathF.Cos(z)
                                   - MathF.Sin(x) * MathF.Sin(y) * MathF.Sin(z),
            TpmsPattern.Lidinoid => 0.5f * (
                                        MathF.Sin(2f * x) * MathF.Cos(y) * MathF.Sin(z)
                                        + MathF.Sin(2f * y) * MathF.Cos(z) * MathF.Sin(x)
                                        + MathF.Sin(2f * z) * MathF.Cos(x) * MathF.Sin(y))
                                    - 0.5f * (
                                        MathF.Cos(2f * x) * MathF.Cos(2f * y)
                                        + MathF.Cos(2f * y) * MathF.Cos(2f * z)
                                        + MathF.Cos(2f * z) * MathF.Cos(2f * x))
                                    + 0.35f,
            TpmsPattern.Neovius => 3f * (MathF.Cos(x) + MathF.Cos(y) + MathF.Cos(z))
                                   + 4f * MathF.Cos(x) * MathF.Cos(y) * MathF.Cos(z),
            TpmsPattern.Iwp => 2f * (
                                   MathF.Cos(x) * MathF.Cos(y)
                                   + MathF.Cos(y) * MathF.Cos(z)
                                   + MathF.Cos(z) * MathF.Cos(x))
                               - (MathF.Cos(2f * x) + MathF.Cos(2f * y) + MathF.Cos(2f * z)),
            TpmsPattern.Frd => 4f * MathF.Cos(x) * MathF.Cos(y) * MathF.Cos(z)
                               - (
                                   MathF.Cos(2f * x) * MathF.Cos(2f * y)
                                   + MathF.Cos(2f * y) * MathF.Cos(2f * z)
                                   + MathF.Cos(2f * z) * MathF.Cos(2f * x)),
            _ => throw new InvalidOperationException($"Unsupported TPMS pattern '{_recipe.Pattern}'."),
        };
    }
}

internal static class CellSizeFieldBuilder
{
    public static ScalarField Build(
        BBox3 bounds,
        NumericVector3 center,
        TpmsCellSizeMode mode,
        float minCellSizeMm,
        float maxCellSizeMm)
    {
        var field = new ScalarField();
        var step = MathF.Max(Library.fVoxelSizeMM * 2f, 1f);
        var safeMin = MathF.Max(MathF.Min(minCellSizeMm, maxCellSizeMm), 1f);
        var safeMax = MathF.Max(MathF.Max(minCellSizeMm, maxCellSizeMm), safeMin + 0.1f);
        var radialExtent = MathF.Max(
            NumericVector3.Distance(bounds.vecMin, center),
            NumericVector3.Distance(bounds.vecMax, center));
        radialExtent = MathF.Max(radialExtent, 1f);

        for (var z = bounds.vecMin.Z; z <= bounds.vecMax.Z + 0.001f; z += step)
        {
            for (var y = bounds.vecMin.Y; y <= bounds.vecMax.Y + 0.001f; y += step)
            {
                for (var x = bounds.vecMin.X; x <= bounds.vecMax.X + 0.001f; x += step)
                {
                    var point = new NumericVector3(x, y, z);
                    var normalized = mode switch
                    {
                        TpmsCellSizeMode.AxialX => Normalize(point.X, bounds.vecMin.X, bounds.vecMax.X),
                        TpmsCellSizeMode.AxialY => Normalize(point.Y, bounds.vecMin.Y, bounds.vecMax.Y),
                        TpmsCellSizeMode.AxialZ => Normalize(point.Z, bounds.vecMin.Z, bounds.vecMax.Z),
                        TpmsCellSizeMode.Radial => Math.Clamp(
                            NumericVector3.Distance(point, center) / radialExtent,
                            0f,
                            1f),
                        _ => 0f,
                    };

                    var cellSize = safeMin + (safeMax - safeMin) * normalized;
                    field.SetValue(point, cellSize / Library.fVoxelSizeMM);
                }
            }
        }

        return field;
    }

    private static float Normalize(float value, float min, float max)
    {
        var span = max - min;
        return span <= 1e-5f ? 0f : Math.Clamp((value - min) / span, 0f, 1f);
    }
}

internal static class TpmsMappings
{
    public static TpmsCellSizeMode ToTpmsCellSizeMode(this VariableCellMode mode)
    {
        return mode switch
        {
            VariableCellMode.AxialX => TpmsCellSizeMode.AxialX,
            VariableCellMode.AxialY => TpmsCellSizeMode.AxialY,
            VariableCellMode.AxialZ => TpmsCellSizeMode.AxialZ,
            VariableCellMode.Radial => TpmsCellSizeMode.Radial,
            _ => TpmsCellSizeMode.None,
        };
    }
}
