using System;
using System.IO;
using System.Runtime.InteropServices;
using SolidWorks.Interop.sldworks;
using SolidWorks.Interop.swconst;

namespace VPipeRobotSolidWorks
{
    internal static class PublishV3Assembly
    {
        [STAThread]
        private static int Main(string[] args)
        {
            SldWorks sw=null;
            ModelDoc2 model=null;
            try
            {
                sw=(SldWorks)Marshal.GetActiveObject("SldWorks.Application.34");
                string file=Path.GetFullPath(args[0]);
                string folder=Path.GetDirectoryName(file);
                string station=Path.GetFileNameWithoutExtension(file).Substring("V3_Robot_".Length);
                if(args.Length>1 && args[1]=="--relief")
                {
                    foreach(string side in new[]{"Drive","Opposite"})
                    {
                        string root="V3_Front_"+side+"_Rail_";
                        string previous=Path.Combine(folder,"parts",root+"Seated.SLDPRT");
                        string updated=Path.Combine(folder,"parts",root+"WireRelief.SLDPRT");
                        if(!sw.ReplaceReferencedDocument(file,previous,updated))
                            throw new InvalidOperationException("Failed spring seat replacement: "+previous);
                    }
                    return 0;
                }
                if(args.Length>1 && (args[1]=="--relink" || args[1]=="--wide-loop"))
                {
                    bool wide=args[1]=="--wide-loop";
                    foreach(string net in new[]{"Power","Signal"})
                    {
                        string oldPath=Path.Combine(folder,"parts","V3_"+net+(wide?"LoopClear_":"Loop_")+station+".SLDPRT");
                        string newPath=Path.Combine(folder,"parts","V3_"+net+(wide?"LoopClear2_":"LoopClear_")+station+".SLDPRT");
                        if(!sw.ReplaceReferencedDocument(file,oldPath,newPath))
                            throw new InvalidOperationException("Failed harness replacement: "+oldPath);
                    }
                    return 0;
                }
                int err=0,warning=0;
                model=sw.OpenDoc6(file,2,1,"",ref err,ref warning);
                if(model==null || err!=0)throw new InvalidOperationException("Open failed "+err);
                var assembly=(AssemblyDoc)model;
                Component2 pipe=null;
                foreach(object item in (object[])assembly.GetComponents(false))
                {
                    Component2 c=(Component2)item;
                    if(Path.GetFileName(c.GetPathName()).StartsWith("TestPipe_ID"))pipe=c;
                }
                if(pipe==null)throw new InvalidOperationException("Missing test pipe");
                if(station=="ID150")pipe.Visible=0;
                model.ClearSelection2(true);
                model.ShowNamedView2("",7);
                model.ViewZoomtofit2();
                if(!model.ForceRebuild3(false))throw new InvalidOperationException("Rebuild failed");
                if(!model.Save3(1,ref err,ref warning) || err!=0)throw new InvalidOperationException("Save failed "+err);
                if(station=="ID150")
                {
                    pipe.SetSuppression2((int)swComponentSuppressionState_e.swComponentSuppressed);
                    if(pipe.GetSuppression()!=(int)swComponentSuppressionState_e.swComponentSuppressed)
                        throw new InvalidOperationException("Test pipe was not suppressed for STEP");
                    model.ForceRebuild3(false);
                    string step=Path.Combine(folder,"V3_Robot_ID150.step");
                    if(!model.Extension.SaveAs(step,0,1,null,ref err,ref warning) || err!=0)
                        throw new InvalidOperationException("STEP export failed "+err);
                    if(new FileInfo(step).Length<1000)throw new InvalidOperationException("STEP too small");
                    Console.WriteLine("STEP="+step);
                }
                return 0;
            }
            catch(Exception e){Console.Error.WriteLine(e);return 1;}
            finally
            {
                if(model!=null && sw!=null)sw.CloseDoc(model.GetTitle());
            }
        }
    }
}
