using System.Text.Json;

namespace Kaiju.Engine.Specifications;

/// <summary>
/// Physics specification for nozzles, impellers, injectors, ducts, and manifolds.
/// The rule engine derives throat area, expansion ratio, cooling geometry, and
/// minimum pressure-wall thickness before geometry generation.
/// </summary>
public class PropulsionSpec : IGeometrySpec
{
    public string SpecId { get; } = Guid.NewGuid().ToString("N")[..12];
    public string Name { get; set; } = "PropulsionComponent";
    public SpecDomain Domain => SpecDomain.Propulsion;

    public PropulsionArchitecture Architecture { get; set; } = PropulsionArchitecture.ConvergingDivergingNozzle;
    public string WorkingFluid { get; set; } = "air";
    public string Material { get; set; } = "Inconel_718";

    public float ChamberPressurePa { get; set; } = 1_000_000f;
    public float AmbientPressurePa { get; set; } = 101_325f;
    public float InletTemperatureK { get; set; } = 900f;
    public float MassFlowKgSec { get; set; } = 0.2f;
    public float TargetThrustN { get; set; } = 200f;
    public float SafetyFactor { get; set; } = 2.0f;

    public float LengthMM { get; set; } = 120f;
    public float InletDiameterMM { get; set; } = 48f;
    public float ThroatDiameterMM { get; set; } = 18f;
    public float ExitDiameterMM { get; set; } = 58f;
    public int CoolingChannelCount { get; set; } = 12;

    public float DerivedThroatAreaMM2 { get; internal set; }
    public float DerivedExpansionRatio { get; internal set; }
    public float DerivedMinWallThicknessMM { get; internal set; }
    public float DerivedCoolingChannelDiameterMM { get; internal set; }

    public bool RequiresStructural => true;
    public bool RequiresFluid => true;
    public bool RequiresThermal => InletTemperatureK > 450f;

    public IReadOnlyList<BoundaryCondition> BoundaryConditions => new List<BoundaryCondition>
    {
        new("pressure_inlet", "inlet", new[] { ChamberPressurePa }, "Pa"),
        new("pressure_outlet", "exit", new[] { AmbientPressurePa }, "Pa"),
        new("temperature", "inlet", new[] { InletTemperatureK }, "K"),
        new("mass_flow", "inlet", new[] { MassFlowKgSec }, "kg/s"),
    };

    public ValidationResult Validate()
    {
        var errors = new List<string>();
        var warnings = new List<string>();

        if (ChamberPressurePa <= AmbientPressurePa)
            errors.Add("ChamberPressurePa must be greater than AmbientPressurePa.");
        if (MassFlowKgSec <= 0)
            errors.Add("MassFlowKgSec must be positive.");
        if (TargetThrustN <= 0)
            warnings.Add("TargetThrustN is not positive; propulsion efficiency checks will be weak.");
        if (SafetyFactor < 1.25f)
            errors.Add("SafetyFactor must be at least 1.25 for pressure propulsion hardware.");
        if (LengthMM <= 0 || InletDiameterMM <= 0 || ThroatDiameterMM <= 0 || ExitDiameterMM <= 0)
            errors.Add("Propulsion dimensions must be positive.");
        if (ThroatDiameterMM >= InletDiameterMM)
            warnings.Add("ThroatDiameterMM is not smaller than inlet diameter; nozzle contraction is weak.");
        if (ExitDiameterMM <= ThroatDiameterMM && Architecture == PropulsionArchitecture.ConvergingDivergingNozzle)
            warnings.Add("Exit diameter is not larger than throat diameter for a converging-diverging nozzle.");
        if (InletTemperatureK > 1200f && !Material.Contains("Inconel", StringComparison.OrdinalIgnoreCase))
            warnings.Add("High gas temperature detected; consider Inconel, Haynes, GRCop, or ceramic materials.");

        return errors.Count > 0
            ? new ValidationResult(false, errors, warnings)
            : new ValidationResult(true, Array.Empty<string>(), warnings);
    }

    public string ToJson() => JsonSerializer.Serialize(this, new JsonSerializerOptions { WriteIndented = true });
}

public enum PropulsionArchitecture
{
    ConvergingDivergingNozzle,
    Impeller,
    Injector,
    Manifold,
    Diffuser,
    RegenerativeNozzle
}
