using UnrealBuildTool;
public class OpticsImaging : ModuleRules {
    public OpticsImaging(ReadOnlyTargetRules target) : base(target) {
        PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
        PublicDependencyModuleNames.AddRange(new [] {"Core","Engine","RenderCore","RHI"});
    }
}
