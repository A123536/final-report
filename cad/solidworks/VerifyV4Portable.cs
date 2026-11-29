using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Web.Script.Serialization;
using SolidWorks.Interop.sldworks;

namespace VPipeRobotSolidWorks
{
    internal static class VerifyV4Portable
    {
        private static SldWorks app;
        private static void Relink(string file,string parts)
        {
            string[] dependencies=(string[])app.GetDocumentDependencies2(file,false,false,false);
            for(int i=1;i<dependencies.Length;i+=2)
            {
                string previous=dependencies[i];
                if(!previous.EndsWith(".SLDPRT",StringComparison.OrdinalIgnoreCase))continue;
                string target=Path.Combine(parts,Path.GetFileName(previous));
                if(!File.Exists(target))throw new InvalidOperationException("Missing "+target);
                if(!previous.Equals(target,StringComparison.OrdinalIgnoreCase) &&
                   !app.ReplaceReferencedDocument(file,previous,target))
                    throw new InvalidOperationException("Reference relink "+previous);
            }
        }
        [STAThread]
        public static int Main(string[] args)
        {
            try
            {
                app=(SldWorks)Activator.CreateInstance(Type.GetTypeFromProgID("SldWorks.Application.34"));
                string root=Path.GetFullPath(args[0]), parts=Path.Combine(root,"parts")+Path.DirectorySeparatorChar;
                var drawings=new List<object>();
                foreach(string name in new[]{"Sensor_PCB_Interface","Center_Axle","Magnet_Cap"})
                {
                    string file=Path.Combine(root,name+".SLDDRW");
                    Relink(file,parts);
                    int error=0,warning=0;
                    ModelDoc2 model=app.OpenDoc6(file,3,1,"",ref error,ref warning);
                    if(model==null || error!=0)throw new InvalidOperationException("Drawing open "+name);
                    try
                    {
                        int count=0;
                        for(View view=(View)((DrawingDoc)model).GetFirstView();view!=null;view=(View)view.GetNextView())
                        {
                            ModelDoc2 source=view.ReferencedDocument;
                            if(source==null)continue;
                            if(!source.GetPathName().StartsWith(parts,StringComparison.OrdinalIgnoreCase))
                                throw new InvalidOperationException("External drawing reference "+source.GetPathName());
                            count++;
                        }
                        if(count!=3 || !model.ForceRebuild3(false) || !model.Save3(1,ref error,ref warning) || error!=0)
                            throw new InvalidOperationException("Drawing rebuild/save "+name);
                        drawings.Add(new{drawing=name,views=count,local_references=true});
                        Console.WriteLine("PORTABLE_DRAWING "+name);
                    }
                    finally {app.CloseDoc(model.GetTitle());}
                }
                string motion=Path.Combine(root,"V4_Robot_Motion.SLDASM");
                Relink(motion,parts);
                int e=0,w=0;
                ModelDoc2 document=app.OpenDoc6(motion,2,1,"",ref e,ref w);
                if(document==null || e!=0)throw new InvalidOperationException("Motion reopen");
                int mates=0;
                try
                {
                    foreach(Component2 c in (object[])((AssemblyDoc)document).GetComponents(false))
                        if(!c.GetPathName().StartsWith(parts,StringComparison.OrdinalIgnoreCase))
                            throw new InvalidOperationException("External motion reference "+c.GetPathName());
                    for(Feature group=(Feature)document.FirstFeature();group!=null;group=(Feature)group.GetNextFeature())
                        if(group.GetTypeName2()=="MateGroup")
                            for(Feature feature=(Feature)group.GetFirstSubFeature();feature!=null;feature=(Feature)feature.GetNextSubFeature())
                                if(feature.GetSpecificFeature2() is Mate2)mates++;
                    if(mates!=95 || !document.ForceRebuild3(false) || !document.Save3(1,ref e,ref w) || e!=0)
                        throw new InvalidOperationException("Motion mate persistence");
                }
                finally {app.CloseDoc(document.GetTitle());}
                File.WriteAllText(Path.Combine(root,"portable_native.json"),
                    new JavaScriptSerializer().Serialize(new{drawings=drawings,motion_mates=mates}));
                return 0;
            }
            catch(Exception ex){Console.Error.WriteLine(ex);return 1;}
        }
    }
}
