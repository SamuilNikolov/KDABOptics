using UnrealBuildTool;
public class KDABOptics : ModuleRules {
    public KDABOptics(ReadOnlyTargetRules target) : base(target) {
        PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
        PublicDependencyModuleNames.AddRange(new [] {"Core","CoreUObject","Engine","CesiumRuntime"});
        PrivateDependencyModuleNames.AddRange(new [] {"Networking","Sockets","Json","OpticsImaging","RenderCore","RHI","InputCore","ProceduralMeshComponent"});
    }
}
