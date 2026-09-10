using System.Text.Json;

namespace Kaiju.Engine.Specifications;

/// <summary>
/// Specification for mufflers, resonators, acoustic liners, and attenuating
/// cellular structures. The rule engine derives resonant chamber and pore
/// geometry from target frequency and attenuation.
/// </summary>
public class AcousticSpec : IGeometrySpec
{
    public string SpecId { get; } = Guid.NewGuid().ToString("N")[..12];
    public string Name { get; set; } = "AcousticDevice";
    public SpecDomain Domain => SpecDomain.Acoustic;

    public AcousticArchitecture Architecture { get; set; } = AcousticArchitecture.HelmholtzArray;
    public string Fluid { get; set; } = "air";
    public string Material { get; set; } = "ABS";

    public float TargetFrequencyHz { get; set; } = 500f;
    public float BandwidthHz { get; set; } = 180f;
    public float TargetAttenuationDb { get; set; } = 18f;
    public float FlowRateLitreSec { get; set; } = 0f;
    public float MaxPressureDropPa { get; set; } = 250f;
    public float SoundSpeedMS { get; set; } = 343f;

    public float LengthMM { get; set; } = 180f;
    public float CrossSectionAreaCM2 { get; set; } = 36f;
    public int ChamberCount { get; set; } = 6;
    public float PorosityFraction { get; set; } = 0.25f;

    public float DerivedQuarterWaveLengthMM { get; internal set; }
    public float DerivedChamberLengthMM { get; internal set; }
    public float DerivedPerforationDiameterMM { get; internal set; }
    public float DerivedOpenAreaRatio { get; internal set; }

    public bool RequiresStructural => false;
    public bool RequiresFluid => FlowRateLitreSec > 0f;
    public bool RequiresThermal => false;

    public IReadOnlyList<BoundaryCondition> BoundaryConditions => new List<BoundaryCondition>
    {
        new("acoustic_source", "inlet", new[] { TargetFrequencyHz, TargetAttenuationDb }, "Hz,dB"),
        new("pressure_outlet", "outlet", new[] { 0f }, "Pa"),
    };

    public ValidationResult Validate()
    {
        var errors = new List<string>();
        var warnings = new List<string>();

        if (TargetFrequencyHz <= 0)
            errors.Add("TargetFrequencyHz must be positive.");
        if (BandwidthHz < 0)
            errors.Add("BandwidthHz cannot be negative.");
        if (TargetAttenuationDb <= 0)
            warnings.Add("TargetAttenuationDb is not positive; acoustic optimization target is weak.");
        if (LengthMM <= 0 || CrossSectionAreaCM2 <= 0)
            errors.Add("LengthMM and CrossSectionAreaCM2 must be positive.");
        if (ChamberCount <= 0)
            errors.Add("ChamberCount must be positive.");
        if (PorosityFraction is < 0.02f or > 0.85f)
            errors.Add("PorosityFraction must be between 0.02 and 0.85.");
        if (FlowRateLitreSec > 0 && MaxPressureDropPa <= 0)
            errors.Add("MaxPressureDropPa must be positive when flow is present.");

        return errors.Count > 0
            ? new ValidationResult(false, errors, warnings)
            : new ValidationResult(true, Array.Empty<string>(), warnings);
    }

    public string ToJson() => JsonSerializer.Serialize(this, new JsonSerializerOptions { WriteIndented = true });
}

public enum AcousticArchitecture
{
    HelmholtzArray,
    QuarterWaveResonator,
    Muffler,
    AcousticLiner,
    MetamaterialPanel,
    BaffleStack
}
