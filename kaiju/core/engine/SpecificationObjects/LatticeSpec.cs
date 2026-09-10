using System.Numerics;
using System.Text.Json;

namespace Kaiju.Engine.Specifications;

/// <summary>
/// Specification for standalone lattice, cellular, and TPMS geometry.
/// This object captures density, cell size, feature-size, and optional load
/// constraints before any voxel lattice is created.
/// </summary>
public class LatticeSpec : IGeometrySpec
{
    public string SpecId { get; } = Guid.NewGuid().ToString("N")[..12];
    public string Name { get; set; } = "LatticeStructure";
    public SpecDomain Domain => SpecDomain.Lattice;

    public string Topology { get; set; } = "gyroid";
    public string Material { get; set; } = "AlSi10Mg";
    public Vector3 BoundingBoxMM { get; set; } = new(80, 80, 80);

    public float CellSizeMM { get; set; } = 8f;
    public float BeamRadiusMM { get; set; } = 1.2f;
    public float WallThicknessMM { get; set; } = 1.0f;
    public float TargetRelativeDensity { get; set; } = 0.28f;
    public float MinFeatureMM { get; set; } = 0.3f;
    public float DesignLoadN { get; set; } = 0f;
    public float SafetyFactor { get; set; } = 1.8f;

    public float DerivedCellSizeMM { get; internal set; }
    public float DerivedBeamRadiusMM { get; internal set; }
    public float DerivedWallThicknessMM { get; internal set; }
    public float DerivedPorosityFraction { get; internal set; }

    public bool RequiresStructural => DesignLoadN > 0f;
    public bool RequiresFluid => false;
    public bool RequiresThermal => false;

    public IReadOnlyList<BoundaryCondition> BoundaryConditions =>
        DesignLoadN > 0f
            ? new List<BoundaryCondition>
            {
                new("fixed", "bottom_face", new[] { 0f, 0f, 0f }, ""),
                new("force", "top_face", new[] { 0f, 0f, -DesignLoadN }, "N"),
            }
            : Array.Empty<BoundaryCondition>();

    public ValidationResult Validate()
    {
        var errors = new List<string>();
        var warnings = new List<string>();

        if (BoundingBoxMM.X <= 0 || BoundingBoxMM.Y <= 0 || BoundingBoxMM.Z <= 0)
            errors.Add("BoundingBoxMM must have all positive dimensions.");
        if (CellSizeMM <= 0)
            errors.Add("CellSizeMM must be positive.");
        if (BeamRadiusMM <= 0 && WallThicknessMM <= 0)
            errors.Add("Either BeamRadiusMM or WallThicknessMM must be positive.");
        if (TargetRelativeDensity is < 0.05f or > 0.95f)
            errors.Add("TargetRelativeDensity must be between 0.05 and 0.95.");
        if (MinFeatureMM < 0.1f)
            warnings.Add("MinFeatureMM is very small; most real processes need at least 0.3 mm.");
        if (CellSizeMM < BeamRadiusMM * 4f)
            warnings.Add("CellSizeMM is small relative to beam radius; lattice may merge into a solid.");

        return errors.Count > 0
            ? new ValidationResult(false, errors, warnings)
            : new ValidationResult(true, Array.Empty<string>(), warnings);
    }

    public string ToJson() => JsonSerializer.Serialize(this, new JsonSerializerOptions { WriteIndented = true });
}
