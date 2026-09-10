// ============================================================
// Kaiju LCEM — Structural Specification Object
// Physics-first bracket, mount, frame, and structural part design
//
// Caspian AI parses natural language → populates this spec →
// Rule Engine validates → Deterministic Loop generates + refines
//
// Author: ZaneOmotoye / Mantiz
// ============================================================

using System.Numerics;
using System.Text.Json;

namespace Kaiju.Engine.Specifications;

/// <summary>
/// Specification for structural engineering geometry.
/// Covers: brackets, mounts, frames, aerospace fittings,
/// medical implants that are load-bearing, and any part
/// where structural integrity under load is the primary constraint.
/// </summary>
public class StructuralSpec : IGeometrySpec
{
    public string SpecId { get; } = Guid.NewGuid().ToString("N")[..12];
    public string Name { get; set; } = "StructuralPart";
    public SpecDomain Domain => SpecDomain.Structural;

    // ── Physical Inputs ────────────────────────────────────────

    /// <summary>Maximum design load in Newtons.</summary>
    public float MaxLoadN { get; set; } = 1000f;

    /// <summary>
    /// Safety factor (minimum ratio of ultimate strength to applied stress).
    /// Aerospace: 1.5, General: 2.0, Medical: 3.0+
    /// </summary>
    public float SafetyFactor { get; set; } = 2.0f;

    /// <summary>Material name (must exist in MaterialDatabase).</summary>
    public string Material { get; set; } = "AlSi10Mg";

    /// <summary>Maximum allowable displacement under load (mm).</summary>
    public float MaxDisplacementMM { get; set; } = 1.0f;

    /// <summary>
    /// Target volume fraction for topology optimization.
    /// 0.35 = retain only 35% of the bounding volume (lightweight).
    /// Range: 0.15 to 0.85.
    /// </summary>
    public float TargetMassFraction { get; set; } = 0.35f;

    /// <summary>Primary load direction (unit vector).</summary>
    public Vector3 LoadDirection { get; set; } = new(0, -1, 0); // Downward by default

    /// <summary>Bounding box dimensions (mm).</summary>
    public Vector3 BoundingBoxMM { get; set; } = new(100, 80, 50);

    /// <summary>Fixed constraint faces (e.g., "bottom", "left_face").</summary>
    public List<string> FixedFaces { get; set; } = new() { "bottom_face" };

    /// <summary>Load application faces.</summary>
    public List<string> LoadFaces { get; set; } = new() { "top_face" };

    /// <summary>Whether to infill with topology-optimized lattice (vs. solid optimization).</summary>
    public bool UseLatticeInfill { get; set; } = true;

    /// <summary>Lattice type for infill if UseLatticeInfill is true.</summary>
    public string LatticeType { get; set; } = "gyroid"; // "gyroid", "bcc", "voronoi", "octet"

    // ── Derived Constraints (set by Rule Engine) ───────────────

    /// <summary>Minimum wall thickness enforced by material yield strength + pressure.</summary>
    public float DerivedMinWallThicknessMM { get; internal set; }

    /// <summary>Maximum allowable stress (MPa) = YieldStrength / SafetyFactor.</summary>
    public float DerivedMaxAllowableStressMPa { get; internal set; }

    // ── IGeometrySpec ──────────────────────────────────────────

    public bool RequiresStructural => true;
    public bool RequiresFluid => false;
    public bool RequiresThermal => false;

    public IReadOnlyList<BoundaryCondition> BoundaryConditions =>
        FixedFaces
            .Select(f => new BoundaryCondition("fixed", f, new float[] { 0, 0, 0 }, ""))
            .Concat(LoadFaces.Select(f => new BoundaryCondition("force",
                f,
                new[] { LoadDirection.X * MaxLoadN, LoadDirection.Y * MaxLoadN, LoadDirection.Z * MaxLoadN },
                "N")))
            .ToList();

    public ValidationResult Validate()
    {
        var errors = new List<string>();
        var warnings = new List<string>();

        if (MaxLoadN <= 0)
            errors.Add($"MaxLoadN must be positive. Got: {MaxLoadN}N");

        if (SafetyFactor < 1.0f)
            errors.Add($"SafetyFactor must be >= 1.0. Got: {SafetyFactor}");

        if (SafetyFactor < 1.5f)
            warnings.Add($"SafetyFactor of {SafetyFactor} is below aerospace minimum (1.5). Consider increasing.");

        if (string.IsNullOrWhiteSpace(Material))
            errors.Add("Material must be specified.");

        if (TargetMassFraction is < 0.05f or > 0.95f)
            errors.Add($"TargetMassFraction must be between 0.05 and 0.95. Got: {TargetMassFraction}");

        if (BoundingBoxMM.X <= 0 || BoundingBoxMM.Y <= 0 || BoundingBoxMM.Z <= 0)
            errors.Add($"BoundingBoxMM must have all positive dimensions. Got: {BoundingBoxMM}");

        if (!FixedFaces.Any())
            errors.Add("At least one FixedFace (mounting constraint) must be specified.");

        if (!LoadFaces.Any())
            warnings.Add("No LoadFaces specified. Load will be applied as body force.");

        if (MaxDisplacementMM > 10f)
            warnings.Add($"MaxDisplacementMM of {MaxDisplacementMM}mm is very large. This may not be a stiff design.");

        return errors.Count > 0
            ? new ValidationResult(false, errors, warnings)
            : new ValidationResult(true, Array.Empty<string>(), warnings);
    }

    public string ToJson() => JsonSerializer.Serialize(this, new JsonSerializerOptions { WriteIndented = true });
}
