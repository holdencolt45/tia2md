// The Openness V19 surface TiaExport relies on, as ASSUMED (not copied from Siemens).
// Every member here is a claim to verify against the real Siemens.Engineering.dll
// (Object Browser in Visual Studio, or the TIA Openness help). Bodies are dummies.
#pragma warning disable CS0067
using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;

namespace Siemens.Engineering
{
    [Flags] public enum ExportOptions { None = 0, WithDefaults = 1, WithReadOnly = 2 }
    public enum TiaPortalMode { WithoutUserInterface, WithUserInterface }
    public interface IEngineeringObject { object GetAttribute(string name); }
    public interface IEngineeringServiceProvider { T GetService<T>() where T : class; }
    public class EngineeringObject : IEngineeringObject, IEngineeringServiceProvider
    {
        public object GetAttribute(string name) { throw new NotSupportedException(); }
        public T GetService<T>() where T : class { return null; }
    }
    public class Composition<T> : IEnumerable<T>
    {
        public int Count { get { return 0; } }
        public T this[int i] { get { throw new IndexOutOfRangeException(); } }
        public IEnumerator<T> GetEnumerator() { yield break; }
        IEnumerator IEnumerable.GetEnumerator() { return GetEnumerator(); }
    }
    public sealed class TiaPortal : IDisposable
    {
        public TiaPortal(TiaPortalMode mode) { }
        public static IList<TiaPortalProcess> GetProcesses() { return new List<TiaPortalProcess>(); }
        public ProjectComposition Projects { get { return null; } }
        public void Dispose() { }
    }
    public sealed class TiaPortalProcess
    {
        public int Id { get { return 0; } }
        public FileInfo ProjectPath { get { return null; } }
        public TiaPortal Attach() { return null; }
    }
    public sealed class ProjectComposition : Composition<Project> { public Project Open(FileInfo path) { return null; } }
    public sealed class Project : EngineeringObject
    {
        public string Name { get { return null; } }
        public FileInfo Path { get { return null; } }
        public HW.DeviceComposition Devices { get { return null; } }
        public HW.DeviceUserGroupComposition DeviceGroups { get { return null; } }
        public HW.DeviceSystemGroup UngroupedDevicesGroup { get { return null; } }
        public void Close() { }
    }
}

namespace Siemens.Engineering.Compiler
{
    public enum CompilerResultState { Success, Information, Warning, Error }
    public sealed class CompilerResult { public CompilerResultState State; public int ErrorCount; public int WarningCount; public CompilerResultMessageComposition Messages; }
    public sealed class CompilerResultMessage
    {
        public CompilerResultState State { get { return 0; } }
        public string Path { get { return null; } }
        public string Description { get { return null; } }
        public int ErrorCount { get { return 0; } }
        public int WarningCount { get { return 0; } }
        public CompilerResultMessageComposition Messages { get { return null; } }
    }
    public sealed class CompilerResultMessageComposition : System.Collections.Generic.IEnumerable<CompilerResultMessage>
    {
        public int Count { get { return 0; } }
        public System.Collections.Generic.IEnumerator<CompilerResultMessage> GetEnumerator() { yield break; }
        System.Collections.IEnumerator System.Collections.IEnumerable.GetEnumerator() { return GetEnumerator(); }
    }
    public interface ICompilable { CompilerResult Compile(); }
}

namespace Siemens.Engineering.HW
{
    public enum DeviceItemClassifications { None, CPU, HM }
    public sealed class Device : EngineeringObject
    {
        public string Name { get { return null; } }
        public string TypeIdentifier { get { return null; } }
        public DeviceItemComposition DeviceItems { get { return null; } }
    }
    public sealed class DeviceComposition : Composition<Device> { }
    public sealed class DeviceItem : EngineeringObject
    {
        public string Name { get { return null; } }
        public string TypeIdentifier { get { return null; } }
        public DeviceItemClassifications Classification { get { return 0; } }
        public int PositionNumber { get { return 0; } }
        public DeviceItemComposition DeviceItems { get { return null; } }
    }
    public sealed class DeviceItemComposition : Composition<DeviceItem> { }
    public sealed class DeviceUserGroup : EngineeringObject
    {
        public DeviceComposition Devices { get { return null; } }
        public DeviceUserGroupComposition Groups { get { return null; } }
    }
    public sealed class DeviceUserGroupComposition : Composition<DeviceUserGroup> { }
    public sealed class DeviceSystemGroup : EngineeringObject { public DeviceComposition Devices { get { return null; } } }
    public sealed class Node : EngineeringObject
    {
        public string Name { get { return null; } }
        public Subnet ConnectedSubnet { get { return null; } }
    }
    public sealed class NodeComposition : Composition<Node> { }
    public sealed class Subnet : EngineeringObject { public string Name { get { return null; } } }
    public sealed class IoSystem : EngineeringObject { public string Name { get { return null; } } }
    public sealed class IoController : EngineeringObject { public IoSystem IoSystem { get { return null; } } }
    public sealed class IoControllerComposition : Composition<IoController> { }
    public sealed class IoConnector : EngineeringObject { public IoSystem ConnectedToIoSystem { get { return null; } } }
    public sealed class IoConnectorComposition : Composition<IoConnector> { }
    public enum NetType { Unknown, Ethernet, Profibus, Mpi }
}

namespace Siemens.Engineering.HW.Features
{
    public sealed class SoftwareContainer : EngineeringObject { public Software Software { get { return null; } } }
    public class Software : EngineeringObject { }
    public sealed class NetworkInterface : EngineeringObject
    {
        public HW.NodeComposition Nodes { get { return null; } }
        public HW.IoControllerComposition IoControllers { get { return null; } }
        public HW.IoConnectorComposition IoConnectors { get { return null; } }
        public HW.NetType InterfaceType { get { return 0; } }
    }
}

namespace Siemens.Engineering.SW
{
    public sealed class PlcSoftware : HW.Features.Software
    {
        public string Name { get { return null; } }
        public Blocks.PlcBlockSystemGroup BlockGroup { get { return null; } }
        public Tags.PlcTagTableSystemGroup TagTableGroup { get { return null; } }
        public Types.PlcTypeSystemGroup TypeGroup { get { return null; } }
        public ExternalSources.PlcExternalSourceSystemGroup ExternalSourceGroup { get { return null; } }
        public TechnologicalObjects.TechnologicalInstanceDBGroup TechnologicalObjectGroup { get { return null; } }
    }
}

namespace Siemens.Engineering.SW.Blocks
{
    public enum ProgrammingLanguage { Undef, STL, LAD, FBD, SCL, DB, GRAPH, ProDiag, CEM }
    public abstract class PlcBlock : EngineeringObject, ExternalSources.IGenerateSource
    {
        public string Name { get { return null; } }
        public int Number { get { return 0; } }
        public bool IsKnowHowProtected { get { return false; } }
        public bool IsConsistent { get { return true; } }
        public ProgrammingLanguage ProgrammingLanguage { get { return 0; } }
        public void Export(FileInfo path, ExportOptions options) { }
    }
    public sealed class PlcBlockComposition : Composition<PlcBlock> { }
    public abstract class PlcBlockGroup : EngineeringObject
    {
        public string Name { get { return null; } }
        public PlcBlockComposition Blocks { get { return null; } }
        public PlcBlockUserGroupComposition Groups { get { return null; } }
    }
    public sealed class PlcBlockSystemGroup : PlcBlockGroup { public PlcSystemBlockGroupComposition SystemBlockGroups { get { return null; } } }
    public sealed class PlcBlockUserGroup : PlcBlockGroup { }
    public sealed class PlcBlockUserGroupComposition : Composition<PlcBlockUserGroup> { }
    public sealed class PlcSystemBlockGroup : PlcBlockGroup { }
    public sealed class PlcSystemBlockGroupComposition : Composition<PlcSystemBlockGroup> { }
}

namespace Siemens.Engineering.SW.Tags
{
    public sealed class PlcTagTable : EngineeringObject
    {
        public string Name { get { return null; } }
        public void Export(FileInfo path, ExportOptions options) { }
    }
    public sealed class PlcTagTableComposition : Composition<PlcTagTable> { }
    public abstract class PlcTagTableGroup : EngineeringObject
    {
        public string Name { get { return null; } }
        public PlcTagTableComposition TagTables { get { return null; } }
        public PlcTagTableUserGroupComposition Groups { get { return null; } }
    }
    public sealed class PlcTagTableSystemGroup : PlcTagTableGroup { }
    public sealed class PlcTagTableUserGroup : PlcTagTableGroup { }
    public sealed class PlcTagTableUserGroupComposition : Composition<PlcTagTableUserGroup> { }
}

namespace Siemens.Engineering.SW.Types
{
    public sealed class PlcType : EngineeringObject, ExternalSources.IGenerateSource
    {
        public string Name { get { return null; } }
        public bool IsKnowHowProtected { get { return false; } }
        public void Export(FileInfo path, ExportOptions options) { }
    }
    public sealed class PlcTypeComposition : Composition<PlcType> { }
    public abstract class PlcTypeGroup : EngineeringObject
    {
        public string Name { get { return null; } }
        public PlcTypeComposition Types { get { return null; } }
        public PlcTypeUserGroupComposition Groups { get { return null; } }
    }
    public sealed class PlcTypeSystemGroup : PlcTypeGroup { }
    public sealed class PlcTypeUserGroup : PlcTypeGroup { }
    public sealed class PlcTypeUserGroupComposition : Composition<PlcTypeUserGroup> { }
}

namespace Siemens.Engineering.SW.ExternalSources
{
    public interface IGenerateSource { }
    [Flags] public enum GenerateOptions { None = 0, WithDependencies = 1 }
    public sealed class PlcExternalSourceSystemGroup : EngineeringObject
    {
        public void GenerateSource(IEnumerable<IGenerateSource> sources, FileInfo sourceFile, GenerateOptions options) { }
    }
}

namespace Siemens.Engineering.SW.TechnologicalObjects
{
    // Types named as in the TIA Portal Openness V19/V20 technology-object docs.
    // UNVERIFIED: live in Siemens.Engineering.dll under this namespace on V19
    // (V21 moved them to Siemens.Engineering.Step7.dll).
    public sealed class TechnologicalInstanceDB : EngineeringObject
    {
        public string Name { get { return null; } }
        public int Number { get { return 0; } }
        public bool IsKnowHowProtected { get { return false; } }
        public bool IsConsistent { get { return true; } }
        public void Export(FileInfo path, ExportOptions options) { }
    }
    public sealed class TechnologicalInstanceDBComposition : Composition<TechnologicalInstanceDB> { }
    public sealed class TechnologicalInstanceDBGroup : EngineeringObject
    {
        public string Name { get { return null; } }
        public TechnologicalInstanceDBComposition TechnologicalObjects { get { return null; } }
        public TechnologicalInstanceDBUserGroupComposition Groups { get { return null; } }
    }
    public sealed class TechnologicalInstanceDBUserGroup : EngineeringObject
    {
        public string Name { get { return null; } }
        // UNVERIFIED: objects in a user group, by analogy with PlcBlockUserGroup.Blocks.
        public TechnologicalInstanceDBComposition TechnologicalObjects { get { return null; } }
        public TechnologicalInstanceDBUserGroupComposition Groups { get { return null; } }
    }
    public sealed class TechnologicalInstanceDBUserGroupComposition : Composition<TechnologicalInstanceDBUserGroup> { }
}
