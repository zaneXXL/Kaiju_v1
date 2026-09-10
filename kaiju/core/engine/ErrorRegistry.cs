namespace Kaiju.Server;

public sealed record KaijuErrorDefinition(string Code, string Message, string Severity, string RecoveryHint);

public static class ErrorRegistry
{
    private static readonly Dictionary<string, KaijuErrorDefinition> Definitions = new(StringComparer.OrdinalIgnoreCase)
    {
        ["KAIJU_GEOMETRY_UNSUPPORTED"] = new(
            "KAIJU_GEOMETRY_UNSUPPORTED",
            "The requested geometry command is not supported by the active engine.",
            "error",
            "Use a supported shape, boolean, lattice, field, simulation, or Phase 6 feature command."),
        ["KAIJU_SOLVER_INPUT_REQUIRED"] = new(
            "KAIJU_SOLVER_INPUT_REQUIRED",
            "A solver was started without the required mesh, field, or boundary-condition input.",
            "warning",
            "Select a shape and provide real simulation inputs before running the solver."),
        ["KAIJU_NATIVE_LIBRARY_MISSING"] = new(
            "KAIJU_NATIVE_LIBRARY_MISSING",
            "PicoGK native runtime was not found in the output directory.",
            "critical",
            "Restore vendor/picogk_native/PicoGKnative.dll and rebuild the project."),
        ["KAIJU_RUNTIME_ERROR"] = new(
            "KAIJU_RUNTIME_ERROR",
            "Kaiju encountered a runtime error.",
            "error",
            "Open logs/kaiju_errors.log for context and retry the operation."),
    };

    public static KaijuErrorDefinition Resolve(string code)
    {
        if (Definitions.TryGetValue(code, out var definition))
        {
            return definition;
        }
        return new KaijuErrorDefinition(code, "Unknown Kaiju error.", "error", "Check logs for details.");
    }

    public static IReadOnlyList<KaijuErrorDefinition> All()
    {
        return Definitions.Values.OrderBy(item => item.Code, StringComparer.OrdinalIgnoreCase).ToList();
    }
}
