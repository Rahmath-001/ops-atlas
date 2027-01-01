"use strict";
const el=id=>document.getElementById(id), q=el("question"), submit=el("submit"), state=el("state"), output=el("output");
const make=(tag,text="",className="")=>{const n=document.createElement(tag);n.textContent=text;if(className)n.className=className;return n;};
const button=(text,action,cls="secondary")=>{const b=make("button",text,cls);b.type="button";b.addEventListener("click",action);return b;};
const api=async(path,payload)=>{
  const options=payload===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)};
  const response=await fetch(path,options);const data=await response.json();
  if(!response.ok)throw Error(data.error||"Request failed.");
  return data;
};
const showError=(container,error)=>container.replaceChildren(make("p",error.message||"Unavailable.","muted"));
const describe=(pairs)=>{const dl=make("dl","","definition-list");for(const [k,v] of pairs){dl.append(make("dt",k),make("dd",v===null||v===undefined?"Not recorded":String(v)));}return dl;};
const diagnostics=pairs=>{const details=make("details","","source-diagnostics");details.append(make("summary","Ranking diagnostics"),describe(pairs));return details;};
const labels={evidence:"EVIDENCE ONLY",answered:"MODEL ANSWER",refused:"INSUFFICIENT EVIDENCE",model_unavailable:"MODEL UNAVAILABLE"};
let history=[],currentRows=[],page=0,selectedId=null,sourceRequest=0,inboxFiles=[],inboxSnapshot=null,reports={};
const perPage=15;
const setState=(title,message,error=false)=>{state.replaceChildren(make("h3",title),make("p",message));state.hidden=false;state.classList.toggle("error",error);output.hidden=true;};
const count=()=>{el("count").textContent=q.value.length+" / 500";};
q.addEventListener("input",count);
document.querySelectorAll(".example").forEach(b=>b.addEventListener("click",()=>{q.value=b.textContent;count();q.focus();}));
const views=["ask","corpus","inbox","quality","history"];
async function switchView(view,focus=true,updateURL=true){
  if(!views.includes(view))view="ask";document.body.dataset.currentView=view;
  if(updateURL&&location.hash!=="#"+view)window.history.pushState(null,"","#"+view);
  document.querySelectorAll("[data-panel]").forEach(s=>s.hidden=s.id!=="view-"+view);
  document.querySelectorAll("[data-view]").forEach(b=>b.dataset.view===view?b.setAttribute("aria-current","page"):b.removeAttribute("aria-current"));
  if(focus){const head=el("view-"+view).querySelector("h1,h2");if(head){head.tabIndex=-1;head.focus();}}
  if(view==="corpus")await loadCorpus();
  if(view==="inbox")await loadInbox();
  if(view==="quality")await Promise.all([loadEvaluation(),loadModel()]);
  if(view==="history"){renderHistory();await loadOverview();}
}
document.querySelectorAll("[data-view]").forEach(b=>b.addEventListener("click",()=>switchView(b.dataset.view)));
window.addEventListener("hashchange",()=>switchView(location.hash.slice(1),false,false));
async function loadOverview(){
  try{
    const data=await api("/api/overview");
    el("m-sections").textContent=data.indexed_sections;el("m-docs").textContent=data.imported_documents;
    el("m-traces").textContent=data.trace_count;
    el("m-latency").textContent=data.mean_trace_ms===null?"Optional metadata logging":"Mean recorded query "+data.mean_trace_ms+" ms";
    const list=el("trace-list");list.replaceChildren();
    if(!data.traces.length)list.append(make("p","No saved traces.","muted"));
    for(const t of data.traces){
      const row=make("div","","trace-row");
      row.append(make("strong",labels[t.outcome]||t.outcome),make("span",t.elapsed_ms+" ms · "+t.source_count+" source(s)"),make("span",t.provider+" / "+t.retrieval),make("span",t.event_at+" · "+t.chars+" characters"));
      list.append(row);
    }
  }catch(e){showError(el("trace-list"),e);}
}
async function loadModel(){
  try{
    const d=await api("/api/model");
    el("m-model").textContent=d.ready?"Ready":d.binary_present?"Not ready":"Unavailable";
    el("m-model-reason").textContent=d.ready?"Local model and memory confirmed":d.binary_present?"Binary present · not ready":"Local binary not verified";
    const target=el("model-readiness");
    target.replaceChildren(make("span",d.ready?"READY":"NOT READY",d.ready?"chip":"chip warn"),describe([
      ["Local binary",d.binary_present?"Present":"Not found"],["Free RAM",d.free_ram_gib==null?"Unknown":d.free_ram_gib+" GiB"],
      ["Memory guard",d.memory_ready?"Pass":"Not passed"],["Server",d.server_ready?"Responding":"Unavailable"],["Model installed",d.model_installed?"Yes":"Not verified"],
      ["Configured model",d.model||"qwen2.5:0.5b"],["Status",d.reason||"No detail."]]));
  }catch(e){el("m-model").textContent="Unavailable";showError(el("model-readiness"),e);}
}
function provenanceLabel(p){return p?(p.source_kind==="user-selected"?"User-selected: ":"Synthetic: ")+p.path+" · version "+p.version+(p.page?" · page "+p.page:" · lines "+p.line_start+"-"+p.line_end):"Original synthetic handbook section";}
function renderQuery(data){
  state.hidden=true;output.hidden=false;
  el("badge").textContent=labels[data.status]||"RESULT";el("badge").dataset.status=data.status;
  el("mode").textContent="Provider: "+(data.provider||"none")+" · "+(data.retrieval||"lexical");
  el("duration").textContent=data.elapsed_ms!=null?data.elapsed_ms+" ms":"";
  el("reason").textContent=[data.reason,data.model_warning,data.retrieval_warning,data.trace_warning].filter(Boolean).join(" ");
  const answer=typeof data.answer==="string"&&data.answer.trim();
  el("answer").hidden=!answer;el("answer-heading").textContent=data.status==="answered"?"Model-selected evidence":"Retrieved excerpt";el("answer-text").textContent=answer||"";
  const sources=Array.isArray(data.sources)?data.sources:[];
  el("sources").replaceChildren();el("sources-title").textContent=sources.length?"Source evidence ("+sources.length+")":"No source evidence";
  for(const source of sources){
    const cited=Array.isArray(data.citations)&&data.citations.includes(source.id);
    const card=make("article");
    card.append(make("h4",source.title+" / "+source.section),
      make("div","Source "+source.id+" · Updated "+source.updated+(cited?" · Cited":""),"meta"),
      make("p",provenanceLabel(source.provenance)),
      make("p",source.excerpt),
      diagnostics([["BM25 (ranking)",source.bm25],["Matched terms",(source.matched_terms||[]).join(", ")],...(source.rrf===undefined?[]:[["Hybrid rank score",source.rrf],["Secondary similarity",source.secondary_similarity]])]),
      button("Inspect source",async()=>{selectedId=source.id;el("corpus-filter").value="";el("file-filter").value="";page=0;await switchView("corpus");await openSource(source.id,source.provenance);}));
    el("sources").append(card);
  }
}
el("query-form").addEventListener("submit",async event=>{
  event.preventDefault();const question=q.value.trim();
  if(!question||question.length>500){setState("Enter a question","Use 1–500 characters.",true);q.focus();return;}
  const provider=el("provider").value,retrieval=el("retrieval").value,trace=el("save-trace").checked,remember=el("save-session").checked;
  submit.disabled=true;submit.textContent="Searching.";el("query-form").setAttribute("aria-busy","true");setState("Checking your question","Searching indexed local documents.");
  try{
    const data=await api("/api/query",{question,provider,retrieval,trace});
    renderQuery(data);
    if(remember){history.unshift({question,provider,retrieval,outcome:data.status,time:new Date().toLocaleTimeString()});history=history.slice(0,30);}
    if(trace)await loadOverview();
    if(window.matchMedia("(max-width: 780px)").matches&&!el("view-ask").hidden)el("results-title").focus();
  }catch(error){setState("Unable to complete the request",error.message||"Unknown error.",true);}
  finally{el("query-form").removeAttribute("aria-busy");submit.disabled=false;submit.textContent="Find evidence →";}
});
async function loadCorpus(){
  try{const d=await api("/api/corpus");currentRows=d.sections;const f=el("file-filter"),previous=f.value;f.replaceChildren();for(const [value,label] of [["","All sources"],["legacy","Original synthetic handbook"],...d.documents.map(doc=>[doc.document_id,doc.path+" ("+doc.chunks+" chunks)"])]){const option=make("option",label);option.value=value;f.append(option);}if(Array.from(f.options).some(o=>o.value===previous))f.value=previous;renderCorpus();}
  catch(e){showError(el("corpus-list"),e);}
}
function renderCorpus(){
  const needle=el("corpus-filter").value.trim().toLowerCase();
  const file=el("file-filter").value;const rows=currentRows.filter(s=>(!file||file==="legacy"&&!s.provenance||s.provenance?.document_id===file)&&[s.title,s.section,s.id,s.provenance?.path||""].some(t=>t.toLowerCase().includes(needle)));
  const totalPages=Math.max(1,Math.ceil(rows.length/perPage));page=Math.min(page,totalPages-1);
  el("corpus-count").textContent=rows.length+" matching passages";el("page-num").textContent=(page+1)+" / "+totalPages;
  el("prev-page").disabled=page===0;el("next-page").disabled=page>=totalPages-1;
  const list=el("corpus-list");list.replaceChildren();
  if(!rows.length)list.append(make("p","No matching sources.","muted"));
  for(const s of rows.slice(page*perPage,(page+1)*perPage)){
    const b=button(s.title+" / "+s.section,()=>openSource(s.id),"source-btn");
    b.setAttribute("aria-pressed",String(selectedId===s.id));b.append(make("span",provenanceLabel(s.provenance)));list.append(b);
  }
}
el("file-filter").addEventListener("change",()=>{page=0;renderCorpus();});
el("corpus-filter").addEventListener("input",()=>{page=0;renderCorpus();});
el("prev-page").addEventListener("click",()=>{page=Math.max(0,page-1);renderCorpus();});
el("next-page").addEventListener("click",()=>{page++;renderCorpus();});
el("refresh-corpus").addEventListener("click",async()=>{await loadCorpus();if(selectedId)await openSource(selectedId);});
async function openSource(id,expected=null){
  selectedId=id;renderCorpus();const seq=++sourceRequest,target=el("source-detail");
  target.className="";target.replaceChildren(make("p","Loading indexed passage…","muted"));
  try{
    const s=await api("/api/source?id="+encodeURIComponent(id));if(seq!==sourceRequest)return;
    const heading=make("h3",s.title+" / "+s.section,"source-detail-heading");heading.tabIndex=-1;target.replaceChildren(heading,make("p","Citation ID: "+s.id,"meta"));
    const p=s.provenance;
    if(expected&&(!p||p.chunk_sha256!==expected.chunk_sha256||p.version!==expected.version))target.append(make("p","This source changed after your query. The original retrieved text remains in that result, but rerun the question for current evidence.","warning"));
    const info=[["Indexed/updated",s.updated],["Source",p?p.path:"Original synthetic handbook"]];
    if(p)info.push(["Format",p.format],["Version",p.version],["Chunk",p.chunk_ordinal],p.page?["Page",p.page]:["Lines",p.line_start+"–"+p.line_end],["Document SHA-256",p.document_sha256],["Chunk SHA-256",p.chunk_sha256]);
    if(s.document)info.push(["File size",s.document.bytes+" bytes"],["Indexed chunks",s.document.chunks]);
    target.append(describe(info),make("h4","Exact indexed passage"),make("p",s.body,"passage"),make("h4","Import event history"));
    if(!s.versions.length)target.append(make("p","No imported file history for this original section.","muted"));
    for(const v of s.versions){const card=make("article");card.append(make("strong",v.event+" · version "+v.version),make("p",v.file_name+" · "+v.event_at+" · "+v.count+" chunks"),make("p",v.digest,"meta"));target.append(card);}
    if(s.versions.length)target.append(make("p","Events record metadata only; earlier indexed text is not retained.","note"));
    if(!el("view-corpus").hidden)heading.focus();
  }catch(e){if(seq===sourceRequest)showError(target,e);}
}
async function loadInbox(){
  const container=el("inbox-list");el("confirm-ingest").checked=false;el("ingest").disabled=true;inboxFiles=[];inboxSnapshot=null;
  try{
    const d=await api("/api/inbox");inboxFiles=d.files;inboxSnapshot=d.snapshot;container.replaceChildren();
    if(!d.files.length)container.append(make("p","Inbox is empty. Copy synthetic files into the named folder, then refresh.","muted"));
    for(const f of d.files){const a=make("article");a.append(make("strong",f.name),make("p",f.format.toUpperCase()+" · "+f.bytes+" bytes"));container.append(a);}
  }catch(e){showError(container,e);}
}
el("refresh-inbox").addEventListener("click",loadInbox);
el("confirm-ingest").addEventListener("change",()=>el("ingest").disabled=!el("confirm-ingest").checked||!inboxFiles.length);
el("ingest").addEventListener("click",async()=>{
  if(!el("confirm-ingest").checked||!inboxFiles.length)return;
  const target=el("ingest-results");target.className="";target.textContent="Indexing reviewed files…";el("ingest").disabled=true;el("confirm-ingest").disabled=true;el("refresh-inbox").disabled=true;
  try{
    const data=await api("/api/ingest",{confirm:true,snapshot:inboxSnapshot});target.replaceChildren(make("p",data.files+" file(s) processed."));
    for(const r of data.results){const a=make("article");a.append(make("strong",r.path),make("p",r.event+" · version "+r.version+" · "+r.chunks+" chunks"));target.append(a);}
    await loadOverview();await loadInbox();
  }catch(e){showError(target,e);}
  finally{el("confirm-ingest").checked=false;el("confirm-ingest").disabled=false;el("refresh-inbox").disabled=false;el("ingest").disabled=true;}
});
function metricRows(){
 const rows=[];
 for(const [name,item] of Object.entries(reports)){
   const r=item.report;
   if(r.modes){for(const [mode,m] of Object.entries(r.modes)){rows.push({name:name+" / "+mode,passed:m.top1_or_refusal_passed??m.passed,total:m.total,modified:item.modified,scope:r.scope});}}
   else if(r.extractive)rows.push({name:name+" / extractive",total:r.extractive.total,passed:r.extractive.passed,modified:item.modified,scope:r.scope});
   else rows.push({name,total:r.cases,passed:r.passed,modified:item.modified,scope:"Synthetic top evidence or refusal check."});
 }
 return rows;
}
async function loadEvaluation(){
  try{
    reports=await api("/api/evaluation");const summary=el("eval-summary");summary.replaceChildren();
    const rows=metricRows();
    if(!rows.length)summary.append(make("p","No saved evaluations found.","muted"));
    for(const row of rows){const div=make("div","","eval-row");div.append(make("strong",row.name+" · "+row.passed+" / "+row.total));if(Number.isFinite(row.passed)&&Number.isFinite(row.total)&&row.total>0){const bar=make("div","","bar"),p=make("progress");p.max=row.total;p.value=row.passed;p.setAttribute("aria-label",row.name+" passed cases");bar.append(p);div.append(bar);}div.append(make("span",row.modified+" · "+row.scope));summary.append(div);}
    renderCases();
  }catch(e){showError(el("eval-summary"),e);}
}
function renderCases(){
  const report=reports[el("eval-filter").value]?.report,target=el("eval-cases");target.replaceChildren();
  if(!report){target.append(make("p","Report not available.","muted"));return;}
  const groups=report.modes?Object.entries(report.modes):report.extractive?[["extractive",report.extractive]]:[["lexical",report]];
  for(const [mode,m] of groups){
    target.append(make("h4",mode));
    for(const c of m.results||m.rows||[]){
      const div=make("div","","eval-case"),passed=c.pass??c.passed;
      div.append(make("span",passed?"PASS":"FAIL",passed?"chip":"chip warn"),make("p",c.question||"Question not recorded"),make("p","Expected: "+(c.expected_top||c.expected_path||(c.expected_page?"page "+c.expected_page:"refusal"))+" · Actual: "+((c.actual_sources||c.actual||[c.actual_path||(c.expected_page&&passed?"Page citation validated":c.status==="refused"?"No source":"Not recorded")]).filter(Boolean).join(", ")||"none")+" · "+(c.status||"unknown"),"muted"));
      target.append(div);
    }
  }
}
el("refresh-quality").addEventListener("click",loadEvaluation);el("refresh-model").addEventListener("click",loadModel);el("eval-filter").addEventListener("change",renderCases);
function renderHistory(){
  const target=el("history-list");target.className="";target.replaceChildren();
  if(!history.length){target.className="placeholder";target.textContent="No remembered questions.";return;}
  for(const entry of history){const a=make("article");a.append(make("strong",entry.question),make("p",entry.time+" · "+(labels[entry.outcome]||entry.outcome)+" · "+entry.retrieval),button("Use question",async()=>{await switchView("ask",false);q.value=entry.question;el("provider").value=entry.provider;el("retrieval").value=entry.retrieval;count();q.focus();}));target.append(a);}
}
el("clear-history").addEventListener("click",()=>{history=[];renderHistory();});
el("refresh-traces").addEventListener("click",loadOverview);
el("clear-traces").addEventListener("click",async()=>{
  if(!window.confirm("Delete every saved query trace? Indexed documents and this tab's session history will not be changed."))return;
  try{await api("/api/clear-traces",{confirm:true});await loadOverview();}
  catch(e){showError(el("trace-list"),e);}
});
loadOverview();loadModel();switchView(views.includes(location.hash.slice(1))?location.hash.slice(1):"ask",false,false);


let registeredSnapshot=null,registeredRows=[],registeredEpoch=0;
function resetRegistered(){registeredEpoch++;registeredSnapshot=null;registeredRows=[];el("confirm-registered").checked=false;el("import-registered").disabled=true;}
function selectedRegistered(){
 const selection=[...el("registered-preview").querySelectorAll("input[type=checkbox]:checked")].map(x=>x.value);
 const count=registeredRows.filter(x=>selection.includes(x.file_id)).reduce((n,x)=>n+x.chunks,0);
 return {selection,count};
}
function updateRegistered(){
 const {selection,count}=selectedRegistered();
 el("registered-selection-count").textContent=selection.length+" selected • "+count+" / 400 chunks"+(count>400?" — choose fewer files":"");
 el("import-registered").disabled=!registeredSnapshot||!selection.length||count>400||!el("confirm-registered").checked;
}
el("refresh-registered").addEventListener("click",async()=>{
 resetRegistered();const target=el("registered-preview");el("registered-selection-count").textContent="0 selected";
 try{const rows=await api("/api/registered-sources");const sel=el("registered-select");sel.replaceChildren(make("option","Choose registered folder"));sel.firstChild.value="";
 for(const row of rows){const o=make("option",row.label);o.value=row.id;sel.append(o);} target.textContent=rows.length?"Select a registered folder and preview.":"No registered folders; use the terminal command first.";
 }catch(e){showError(target,e);}
});
el("registered-select").addEventListener("change",()=>{resetRegistered();el("registered-preview").textContent="Preview the selected folder.";el("registered-selection-count").textContent="0 selected";});
el("preview-registered").addEventListener("click",async()=>{
 resetRegistered();const epoch=registeredEpoch,id=el("registered-select").value,target=el("registered-preview");if(!id)return;
 target.textContent="Checking files locally. Nothing is indexed.";el("registered-selection-count").textContent="0 selected";
 try{const result=await api("/api/registered-preview?id="+encodeURIComponent(id));if(epoch!==registeredEpoch||id!==el("registered-select").value)return;
 target.replaceChildren(make("p",result.ready_count+" ready • "+result.rejected_count+" rejected • "+result.skipped_entries+" excluded entries."));
 registeredRows=result.files;
 for(const file of result.files){
   const row=make("article"),label=make("label");
   if(file.status==="ready"){const box=document.createElement("input");box.type="checkbox";box.value=file.file_id;box.checked=false;box.addEventListener("change",()=>{el("confirm-registered").checked=false;updateRegistered();});label.append(box,document.createTextNode(" "+file.path));}
   else label.textContent=file.path;
   row.append(label,make("p",file.status==="ready"?file.bytes+" bytes • "+file.chunks+" chunks • ready":"Rejected: "+file.reason,"muted"));target.append(row);
 }
 if(result.ready_count)registeredSnapshot={id:id,snapshot:result.snapshot};
 updateRegistered();}
 catch(e){if(epoch===registeredEpoch)showError(target,e);}
});
el("confirm-registered").addEventListener("change",updateRegistered);
el("import-registered").addEventListener("click",async()=>{
 const {selection,count}=selectedRegistered();
 if(!registeredSnapshot||!selection.length||count>400||!el("confirm-registered").checked)return;
 const request={...registeredSnapshot,selection,confirm:true};resetRegistered();const target=el("registered-result");
 el("registered-preview").textContent="Import in progress. Preview again for another batch.";el("registered-selection-count").textContent="0 selected";
 try{const result=await api("/api/registered-import",request);target.replaceChildren(make("p",result.files+" selected files processed."));for(const r of result.results)target.append(make("p",r.path+" • "+r.event+" • "+r.chunks+" chunks"));await loadOverview();}
 catch(e){showError(target,e);}
});
