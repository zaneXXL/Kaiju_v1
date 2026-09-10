using System.Numerics;
using System.Text.Json;

namespace Kaiju.Engine.Specifications;

/// <summary>
/// Specification for porous orthopedic and patient-matched implant geometry.
/// It enforces biocompatible material, pore-size, porosity, stiffness, and load
/// constraints before TPMS or lattice generation.
/// </summary>
public class MedicalImplantSpec : IGeometrySpec
{
    public string SpecId { get; } = Guid.NewGuid().ToString("N")[..12];
    public string Name { get; set; } = "MedicalImplant";
    public SpecDomain Domain => SpecDomain.MedicalImplant;

    public ImplantType ImplantType { get; set; } = ImplantType.OrthopedicScaffold;
    public string Material { get; set; } = "Ti6Al4V";
    public string SurfaceTopology { get; set; } = "gyroid";

    public Vector3 BoundingBoxMM { get; set; } = new(60, 30, 25);
    public float LoadN { get; set; } = 1200f;
    public float SafetyFactor { get; set; } = 3.0f;
    public float TargetPorosityFraction { get; set; } = 0.62f;
    public float PoreSizeMicron { get; set; } = 650f;
    public float HostBoneModulusGPa { get; set; } = 18f;
    public float MaxElasticModulusGPa { get; set; } = 45f;
    public float SterilizationTemperatureK { get; set; } = 407f;

    public float DerivedTargetRelativeDensity { get; internal set; }
    public float DerivedCellSizeMM { get; internal set; }
    public float DerivedMinStrutDiameterMM { get; internal set; }
    public float DerivedAllowableStressMPa { get; internal set; }

    public bool RequiresStructural => true;
    public bool RequiresFluid => false;
    public bool RequiresThermal => false;

    public IReadOnlyList<BoundaryCondition> BoundaryConditions => new List<BoundaryCondition>
    {
        new("fixed", "bone_interface", new[] { 0f, 0f, 0f }, ""),
        new("force", "articular_load_face", new[] { 0f, 0f, -LoadN }, "N"),
    };

    public ValidationResult Validate()
    {
        var errors = new List<string>();
        var warnings = new List<string>();

        if (LoadN <= 0)
            errors.Add("LoadN must be positive.");
        if (SafetyFactor < 2.0f)
            errors.Add("Medical implants require SafetyFactor >= 2.0.");
        if (TargetPorosityFraction is < 0.2f or > 0.85f)
            errors.Add("TargetPorosityFraction must be between 0.20 and 0.85.");
        if (PoreSizeMicron is < 200f or > 1500f)
            warnings.Add("PoreSizeMicron is outside the common 200-1500 micron osseointegration range.");
        if (!Material.Contains("Ti", StringComparison.OrdinalIgnoreCase)
            && !Material.Contains("PEEK", StringComparison.OrdinalIgnoreCase)
            && !Material.Contains("Cobalt", StringComparison.OrdinalIgnoreCase))
            warnings.Add("Material is not a common implant material; verify biocompatibility and sterilization.");
        if (BoundingBoxMM.X <= 0 || BoundingBoxMM.Y <= 0 || BoundingBoxMM.Z <= 0)
            errors.Add("BoundingBoxMM must have all positive dimensions.");

        return errors.Count > 0
            ? new ValidationResult(false, errors, warnings)
            : new ValidationResult(true, Array.Empty<string>(), warnings);
    }

    public string ToJson() => JsonSerializer.Serialize(this, new JsonSerializerOptions { WriteIndented = true });
}

public enum ImplantType
{
    OrthopedicScaffold,
    DentalImplant,
    SpinalCage,
    CranialPlate,
    HipCup,
    TraumaPlate
}
