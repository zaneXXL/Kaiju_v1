using System.Text.Json;

namespace Kaiju.Engine.Specifications;

/// <summary>
/// Physics specification for airfoils, aircraft fairings, ducts, and external
/// aerodynamic bodies. CFD targets are captured as first-class constraints.
/// </summary>
public class AerodynamicSpec : IGeometrySpec
{
    public string SpecId { get; } = Guid.NewGuid().ToString("N")[..12];
    public string Name { get; set; } = "AerodynamicBody";
    public SpecDomain Domain => SpecDomain.Aerodynamic;

    public AeroArchitecture Architecture { get; set; } = AeroArchitecture.Airfoil;
    public string Material { get; set; } = "Aluminum_7075";
    public string Fluid { get; set; } = "air";

    public float VelocityMS { get; set; } = 45f;
    public float AirDensityKgM3 { get; set; } = 1.225f;
    public float ReferenceAreaM2 { get; set; } = 0.15f;
    public float TargetLiftN { get; set; } = 200f;
    public float MaxDragN { get; set; } = 45f;
    public float ReynoldsNumber { get; set; } = 500_000f;
    public float AngleOfAttackDeg { get; set; } = 4f;

    public float SpanMM { get; set; } = 400f;
    public float ChordMM { get; set; } = 120f;
    public float ThicknessRatio { get; set; } = 0.12f;
    public float StructuralLoadN { get; set; } = 0f;

    public float DerivedDynamicPressurePa { get; internal set; }
    public float DerivedTargetLiftCoefficient { get; internal set; }
    public float DerivedMaxDragCoefficient { get; internal set; }
    public float DerivedMinSkinThicknessMM { get; internal set; }

    public bool RequiresStructural => StructuralLoadN > 0f;
    public bool RequiresFluid => true;
    public bool RequiresThermal => VelocityMS > 250f;

    public IReadOnlyList<BoundaryCondition> BoundaryConditions => new List<BoundaryCondition>
    {
        new("velocity_inlet", "farfield_inlet", new[] { VelocityMS, 0f, 0f }, "m/s"),
        new("pressure_outlet", "farfield_outlet", new[] { 101_325f }, "Pa"),
        new("angle_of_attack", "body", new[] { AngleOfAttackDeg }, "deg"),
    };

    public ValidationResult Validate()
    {
        var errors = new List<string>();
        var warnings = new List<string>();

        if (VelocityMS <= 0)
            errors.Add("VelocityMS must be positive.");
        if (ReferenceAreaM2 <= 0)
            errors.Add("ReferenceAreaM2 must be positive.");
        if (SpanMM <= 0 || ChordMM <= 0)
            errors.Add("SpanMM and ChordMM must be positive.");
        if (ThicknessRatio is < 0.02f or > 0.4f)
            errors.Add("ThicknessRatio must be between 0.02 and 0.40.");
        if (MathF.Abs(AngleOfAttackDeg) > 18f)
            warnings.Add("Angle of attack is high; stall-sensitive geometry should be validated carefully.");
        if (MaxDragN <= 0)
            warnings.Add("MaxDragN is not positive; drag convergence will only report coefficients.");

        return errors.Count > 0
            ? new ValidationResult(false, errors, warnings)
            : new ValidationResult(true, Array.Empty<string>(), warnings);
    }

    public string ToJson() => JsonSerializer.Serialize(this, new JsonSerializerOptions { WriteIndented = true });
}

public enum AeroArchitecture
{
    Airfoil,
    Wing,
    Fairing,
    Duct,
    Diffuser,
    GroundVehicleBody,
    AircraftBody
}
