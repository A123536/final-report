using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Web.Script.Serialization;
using SolidWorks.Interop.sldworks;

namespace VPipeRobotSolidWorks
{
    internal static class VerifyPrototypePackage
    {
        [STAThread]
        public static int Main(string[] args)
        {
            try
            {
                var app=(SldWorks)Activator.CreateInstance(Type.GetTypeFromProgID("SldWorks.Application.34"));
                string root=Path.GetFullPath(args[0]);
                bool verifyOnly=args.Length>2 && args[2]=="--verify-only";
                string parts=Path.Combine(root,"parts")+Path.DirectorySeparatorChar;
                string sourceParts=Path.GetFullPath(args[1])+Path.DirectorySeparatorChar;
                Directory.CreateDirectory(parts);
                var rows=new List<object>();
                string[] files=Directory.GetFiles(root,"*.SLDASM").Concat(
                    Directory.GetFiles(Path.Combine(root,"drawings"),"*.SLDDRW",SearchOption.AllDirectories)).OrderBy(p=>p).ToArray();
                if(files.Length!=18)throw new InvalidOperationException("Expected 15 assemblies and 3 drawings, found "+files.Length);
                foreach(string path in files)
                {
                    string[] dependencies=(string[])app.GetDocumentDependencies2(path,false,false,false);
                    for(int i=1;!verifyOnly && i<dependencies.Length;i+=2)
                    {
                        string previous=dependencies[i];
                        if(!previous.EndsWith(".SLDPRT",StringComparison.OrdinalIgnoreCase))throw new InvalidOperationException("Unexpected dependency "+previous);
                        string target=Path.Combine(parts,Path.GetFileName(previous));
                        if(!File.Exists(target))
                        {
                            string source=Path.Combine(sourceParts,Path.GetFileName(previous));
                            if(!File.Exists(source))throw new InvalidOperationException("Missing source part "+source);
                            File.Copy(source,target);
                        }
                        if(!previous.Equals(target,StringComparison.OrdinalIgnoreCase) && !app.ReplaceReferencedDocument(path,previous,target))
                            throw new InvalidOperationException("Relink "+previous);
                    }
                    int type=path.EndsWith(".SLDASM",StringComparison.OrdinalIgnoreCase)?2:3;
                    int error=0,warning=0;
                    ModelDoc2 model=null;
                    if(!verifyOnly)
                    {
                        model=app.OpenDoc6(path,type,1,"",ref error,ref warning);
                        if(model==null || error!=0)throw new InvalidOperationException("Package open "+path+" "+error);
                        try
                        {
                            if(!model.ForceRebuild3(false) || !model.Save3(1,ref error,ref warning) || error!=0)
                                throw new InvalidOperationException("Package rebuild/save "+path);
                        }
                        finally {app.CloseDoc(model.GetTitle());}
                    }
                    model=app.OpenDoc6(path,type,3,"",ref error,ref warning);
                    if(model==null || error!=0 || !model.ForceRebuild3(false))throw new InvalidOperationException("Package saved reopen "+path);
                    try
                    {
                        int mates=0,views=0,deferredReferences=0;
                        var components=new List<object>();
                        if(type==2)
                        {
                            foreach(Component2 c in (object[])((AssemblyDoc)model).GetComponents(false))
                            {
                                string reference=c.GetPathName();
                                if(verifyOnly && c.GetSuppression()==0)
                                {
                                    try
                                    {
                                        c.SetSuppression2(2);
                                        var resolved=c.GetModelDoc2() as ModelDoc2;
                                        if(resolved==null || !resolved.GetPathName().StartsWith(parts,StringComparison.OrdinalIgnoreCase))
                                            throw new InvalidOperationException("Deferred reference did not resolve locally "+reference);
                                        reference=resolved.GetPathName();deferredReferences++;
                                    }
                                    finally {c.SetSuppression2(0);}
                                    if(c.GetSuppression()!=0)throw new InvalidOperationException("Restore deferred suppression");
                                }
                                if(!Path.GetFullPath(reference).StartsWith(parts,StringComparison.OrdinalIgnoreCase) || !File.Exists(reference))
                                    throw new InvalidOperationException("External/unresolved reference "+reference);
                                if(c.GetSuppression()!=0)components.Add(new{name=c.Name2,file=Path.GetFileName(reference),transform=(double[])c.Transform2.ArrayData});
                            }
                            for(Feature group=(Feature)model.FirstFeature();group!=null;group=(Feature)group.GetNextFeature())
                                if(group.GetTypeName2()=="MateGroup")
                                    for(Feature feature=(Feature)group.GetFirstSubFeature();feature!=null;feature=(Feature)feature.GetNextSubFeature())
                                        if(feature.GetSpecificFeature2() is Mate2)mates++;
                            string name=Path.GetFileName(path);
                            int expected=name.Contains("Lock_Travel")?7:name.Contains("Lock_Installed")?82:
                                name.Contains("Motion")?75:name.Contains("Insertion")?85:78;
                            if(components.Count!=expected)throw new InvalidOperationException("Active count "+name+" "+components.Count);
                            if((name.Contains("Motion") || name.Contains("Lock_Installed")) && mates!=83)
                                throw new InvalidOperationException("Mate persistence "+name+" "+mates);
                        }
                        else
                        {
                            for(View view=(View)((DrawingDoc)model).GetFirstView();view!=null;view=(View)view.GetNextView())
                            {
                                var source=view.ReferencedDocument as ModelDoc2;
                                if(source==null)continue;
                                if(!source.GetPathName().StartsWith(parts,StringComparison.OrdinalIgnoreCase))throw new InvalidOperationException("Drawing reference");
                                views++;
                            }
                            if(views!=3)throw new InvalidOperationException("Drawing views "+path);
                        }
                        rows.Add(new{file=path.Substring(root.Length+1),local_references=true,reopened_rebuild_passed=true,
                            active_components=components,mates=mates,views=views,suppressed_references_test_loaded=deferredReferences});
                        Console.WriteLine("PORTABLE_NATIVE "+Path.GetFileName(path)+" active "+components.Count+" mates "+mates+" views "+views);
                    }
                    finally {app.CloseDoc(model.GetTitle());}
                }
                File.WriteAllText(Path.Combine(root,verifyOnly?"unpacked_native_validation.json":"portable_native_validation.json"),
                    new JavaScriptSerializer{MaxJsonLength=10000000}.Serialize(new{passed=true,files=rows}));
                return 0;
            }
            catch(Exception ex){Console.Error.WriteLine(ex);return 1;}
        }
    }
}
