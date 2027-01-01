"""Command-line interface for the local evidence workspace."""
import argparse
import json
import sqlite3
from .paths import DEFAULT_DB, BASELINE_CORPUS, BASELINE_CASES
from .rag import ask
from .retrieval import build, evaluate
from .documents import import_directory, list_documents, stats, audit, INPUT_ROOT
from . import sources

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",default=str(DEFAULT_DB))
    modes=parser.add_subparsers(dest="mode",required=True)
    ingest=modes.add_parser("ingest"); ingest.add_argument("--corpus",default=str(BASELINE_CORPUS))
    ask_parser=modes.add_parser("ask"); ask_parser.add_argument("question"); ask_parser.add_argument("--provider",choices=("auto","extractive","ollama"),default="auto"); ask_parser.add_argument("--model",default="qwen2.5:0.5b"); ask_parser.add_argument("--retrieval",choices=("lexical","hybrid"),default="lexical"); ask_parser.add_argument("--embedding-model",default=None); ask_parser.add_argument("--trace",action="store_true")
    ev=modes.add_parser("eval"); ev.add_argument("--cases",default=str(BASELINE_CASES))
    imp=modes.add_parser("import-docs"); imp.add_argument("--source-dir",default=str(INPUT_ROOT))
    modes.add_parser("list-docs"); modes.add_parser("stats")
    aud=modes.add_parser("audit"); aud.add_argument("--limit",type=int,default=30)
    register=modes.add_parser("register-source"); register.add_argument("folder"); register.add_argument("--label",required=True)
    modes.add_parser("list-sources")
    preview=modes.add_parser("preview-source"); preview.add_argument("id")
    imp=modes.add_parser("import-source"); imp.add_argument("id"); imp.add_argument("--snapshot",required=True); imp.add_argument("--file",action="append",required=True); imp.add_argument("--confirm",action="store_true",required=True)
    rm=modes.add_parser("remove-source"); rm.add_argument("id"); rm.add_argument("--confirm",action="store_true",required=True)
    args=parser.parse_args(argv)
    if args.mode=="ingest": output={"indexed":build(args.db,args.corpus)}
    elif args.mode=="ask": output=ask(args.db,args.question,provider=args.provider,model=args.model,retrieval=args.retrieval,embedding_model=args.embedding_model,trace=args.trace)
    elif args.mode=="import-docs": output=import_directory(args.db,args.source_dir)
    elif args.mode=="list-docs": output=list_documents(args.db)
    elif args.mode=="stats": output=stats(args.db)
    elif args.mode=="audit": output=audit(args.db,args.limit)
    elif args.mode in ("register-source","list-sources","preview-source","import-source","remove-source"):
        try:
            if args.mode=="register-source":output=sources.register(args.db,args.folder,args.label)
            elif args.mode=="list-sources":output=sources.list_sources(args.db)
            elif args.mode=="preview-source":output=sources.preview(args.db,args.id)
            elif args.mode=="import-source":output=sources.import_confirmed(args.db,args.id,args.snapshot,args.file)
            else:output=sources.remove(args.db,args.id)
        except (ValueError,OSError,sqlite3.Error) as exc:parser.error(str(exc))
    else: output=evaluate(args.db,args.cases)
    print(json.dumps(output,ensure_ascii=False,indent=2))
