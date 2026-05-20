using Kaiju.Server;
using Microsoft.AspNetCore.Server.Kestrel.Core;

var projectRoot = ResolveProjectRoot();
var smokeOnly = args.Any(arg => string.Equals(arg, "--smoke-only", StringComparison.OrdinalIgnoreCase));
const int GrpcMessageLimitBytes = 128 * 1024 * 1024;

var builder = WebApplication.CreateBuilder(args);

builder.Logging.ClearProviders();
builder.Logging.AddConsole();

builder.WebHost.ConfigureKestrel(options =>
{
    options.ListenLocalhost(5050, listenOptions =>
    {
        listenOptions.Protocols = HttpProtocols.Http2;
    });

    options.ListenLocalhost(5052, listenOptions =>
    {
        listenOptions.Protocols = HttpProtocols.Http1;
    });
});

builder.Services.AddGrpc(options =>
{
    options.MaxReceiveMessageSize = GrpcMessageLimitBytes;
    options.MaxSendMessageSize = GrpcMessageLimitBytes;
});
builder.Services.AddCors(options =>
{
    options.AddPolicy("KaijuGui", policy =>
    {
        policy.WithOrigins(
                "http://localhost:3000",
                "http://127.0.0.1:3000",
                "http://localhost:4173",
                "http://127.0.0.1:4173")
            .AllowAnyHeader()
            .AllowAnyMethod();
    });
});
builder.Services.AddSingleton<FieldEngine>();
builder.Services.AddSingleton(sp => new GeometryStore(0.5f, projectRoot, sp.GetRequiredService<FieldEngine>()));
builder.Services.AddSingleton<CommandDispatcher>();

var app = builder.Build();

app.UseCors("KaijuGui");
app.UseWebSockets();
app.MapGrpcService<GeometryServer>();
GeometryServer.MapMeshEndpoints(app);
app.MapGet("/", () => Results.Text("KAIJU GeometryServer is running. Use gRPC on localhost:5050."));

var geometryStore = app.Services.GetRequiredService<GeometryStore>();
var smokeOutputPath = await geometryStore.RunSmokeTestAsync(
    Path.Combine("dev_support", "artifacts", "test_output.stl"),
    app.Lifetime.ApplicationStopping);

Console.WriteLine($"Smoke test STL written to {smokeOutputPath}");

if (smokeOnly)
{
    return;
}

Console.WriteLine("GeometryServer listening on gRPC http://localhost:5050 and mesh preview http://localhost:5052");
await app.RunAsync();

static string ResolveProjectRoot()
{
    foreach (var start in new[] { Directory.GetCurrentDirectory(), AppContext.BaseDirectory })
    {
        var current = new DirectoryInfo(start);
        while (current is not null)
        {
            if (File.Exists(Path.Combine(current.FullName, "Kaiju.csproj")))
            {
                return current.FullName;
            }

            current = current.Parent;
        }
    }

    return Directory.GetCurrentDirectory();
}
