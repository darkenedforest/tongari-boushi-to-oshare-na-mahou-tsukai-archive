"""V2 draft offline verification of independently signed protected release records."""
import datetime as dt, hashlib, json, os, pathlib, re, sys, base64, urllib.request, urllib.error
RAW="8fdef8956d7b55143f50dfeac7f04d8769ebaab9ac8a3111535e21f275338eaa"
SOURCE="d87e7cc25f3c39497eb07eb7d21661a768550bc0"
BACKEND="d95fcbfaae547a7e7cee7990ec44838dc37a6004"
# Independent protected environment administrators must set these exact pins
# outside the candidate commit before activation. No usable default.
def need(x,msg):
    if not x: raise SystemExit(msg)
def sha(p): return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def exact_hex(s,n): return isinstance(s,str) and re.fullmatch(f"[0-9a-f]{{{n}}}",s)
def unique(pairs):
    d={}
    for k,v in pairs:
        need(k not in d,"duplicate JSON key");d[k]=v
    return d
def load(p): return json.loads(pathlib.Path(p).read_text(encoding="utf8"),object_pairs_hook=unique)
def protected_record(env,pin_env):
    expected=os.environ.get(pin_env,"");need(exact_hex(expected,64),"missing independently approved protected record pin")
    try:data=base64.b64decode(os.environ.get(env,""),validate=True)
    except Exception:raise SystemExit("invalid protected record encoding")
    need(0<len(data)<2_000_000 and hashlib.sha256(data).hexdigest()==expected,"protected record digest mismatch")
    return json.loads(data.decode("utf8"),object_pairs_hook=unique)
def time(s): return dt.datetime.fromisoformat(s.replace("Z","+00:00"))
def freshness(d,max_seconds):
    now=dt.datetime.now(dt.timezone.utc); issued=time(d["issuedUtc"]); expires=time(d["expiresUtc"])
    need(issued<=now<expires and 0<(expires-issued).total_seconds()<=max_seconds,"expired/future attestation")
def current_run():
    run=int(os.environ["GITHUB_RUN_ID"]); attempt=int(os.environ["GITHUB_RUN_ATTEMPT"])
    need(run>0 and attempt>0,"invalid current run/attempt")
    return run,attempt
def control(workflow,verifier,gate):
    d=protected_record("CONTROL_RECORD_B64","APPROVED_CONTROL_RECORD_SHA"); freshness(d,86400)
    need(d["trustModel"]=="independent-protected-environment-record-sha256" and d["ownerPublicationApproved"] is True and d["protectedEnvironmentSettingsReviewed"] is True and d["protectedEnvironmentProofSHA"]=="6a20a52c6f43c1212e6d985fc1bc54df0fb84caa5daf2787db11953b2133b472" and d["noAdminBypassVerified"] is True,"wrong protected trust mode")
    need(d["repository"]==os.environ["GITHUB_REPOSITORY"],"wrong repository")
    run,attempt=current_run();need(d["runId"]==run and d["runAttempt"]==attempt,"wrong current run/attempt authorization")
    need(d["controlCommit"]==os.environ["GITHUB_SHA"]==os.environ["GITHUB_WORKFLOW_SHA"],"wrong exact control commit")
    need(exact_hex(d["controlCommit"],40),"bad commit")
    need(d["workflowRef"]==os.environ["GITHUB_WORKFLOW_REF"] and d["workflowSHA256"]==sha(workflow),"wrong workflow")
    need(d["verifierSHA256"]==sha(verifier) and d["gateSHA256"]==sha(gate),"wrong gate")
    need(d["sourceCommit"]==SOURCE and d["raw"]==RAW,"wrong candidate control authorization")
    need(d["musicProvenanceProofSHA"]=="5c0e061a41e2f7e95554b59064367bca692c5bb348eb358c318c20d25dafa0a1" and d["localTransportProofSHA"]=="5022c45d7c6639158f82334b2f35d81d72ad1b98141491fd997847b49a97c4a5" and d["transportTarSHA"]=="f907d027496c7317548acc6fa4ea7ea2b28dd25bb45d6e08260b08dc416410d8" and re.fullmatch("[1-9][0-9]*",os.environ.get("APPROVED_V17_TAR_GENERATION","")) and re.fullmatch("[1-9][0-9]*",os.environ.get("APPROVED_V17_PROOF_GENERATION","")) and d["tarGeneration"]==os.environ["APPROVED_V17_TAR_GENERATION"] and d["proofGeneration"]==os.environ["APPROVED_V17_PROOF_GENERATION"],"wrong exact supplied material and private transport")
    private_receipt=os.environ.get("APPROVED_V17_PRIVATE_STAGING_RECEIPT_SHA","");need(private_receipt=="c2d67cf71e7320042ea6fde2dbec584a62b500a443e4f1d12ba86c87af0622d8" and d["privateStagingReceiptSHA"]==private_receipt,"missing actual private staging receipt")
    # Exact retested V17 core/prose/optional/local-earned scope, not blanket fidelity.
    current={
      "actualV17ProseEvidenceSHA":"1748e1e8a0bb9ab4ca449bb040ff9b364ae29a46473ebffaa1e710cab3fe14af",
      "actualV17ENCoreEvidenceSHA":"251004c7d28222a30d3ab4817ad81a7b85bc1898336b1339419bfcd33a0ece95",
      "actualV17ITCoreEvidenceSHA":"13e291f67182de649d0a633203db1b527624a4cacbdc31c35f09390358af892a",
      "actualV17OptionalRecoveryEvidenceSHA":"2f4f7f1d53460330620b65b14ac23582863d2727a8a32f23ee2b2ac9d565b023",
      "actualV17OptionalFaultEvidenceSHA":"72d284254bc3d6b53dd66ca380e9e325fe521e071ac6dcf9697a12aa8ca8d32a",
      "actualV17PostTestArtifactEvidenceSHA":"63f02559d7beb24cf01b66542111fb623156710249809b84b8d4369e07ff1cd5",
      "actualV17LocalSignedDownloadsEvidenceSHA":"fd7200077c345355603b7e53ddf662cc435abcb887bfdb3cccffecac33fe940f"
    }
    need(d["currentV17ScopedEvidence"]==current and d["currentV17ScopedEvidenceReviewed"] is True and d["noBroaderFidelityCertification"] is True,"missing exact independently reviewed V17 scoped evidence")
    need(d["currentV18SoundControlEvidence"]=={"sourceCommitProofSHA":"0ade820de03cf4a256286208d5c84a5d6e7315eee2a75821821f458f835f51e3","renderedFieldFixtureSHA":"5f49ec272f87596f5c44758f2f7e08b525a0505bfc680ca5ebb719720ee558b0","renderedModalFixtureSHA":"0a42c4b113091e540c0c85645a877c2b0a6569307d5270a9898e2b5520ddecb0","sourceModuleSHA":"c70c04dbef0f7e88c482623744022bc92b52f557ef85372bf87c232334eeb544","priorV17PublicExactResponseProofSHA":"d82ad279d1773f5eb31ed97817afcddb46b05a85246bc9174ea597876ce9c8c6","renderedCases":49,"fullGameplayRetested":False},"wrong exact V18 scoped sound-control optical evidence")
    need(d["legacyAutoDeploymentDisabled"] is True and d["newWorkflowManualOnlyVerified"] is True and d["oldWorkflowDisableReceiptSHA"]=="c881869e606a506cc46c31339cd1941f236e2c48572718ac332b0b383d5cdacf","legacy auto deployment still active or unverified")
    mode=d["rollbackMode"]; need(mode=="exact-prior-artifact","V18 requires exact prior V17 rollback")
    if mode=="exact-prior-artifact":
        need(d["oldDeployedArtifactVerified"] is True and d["oldDeployedArtifactRaw"]=="513bb87e5a9f60ba831fa90ddc6f16a27e58b0f66f8c1d23b8c973332a6461d7" and d["oldDeployedArtifactId"]==17985112942 and d["oldDeployedArtifactDigest"]=="a67200b00b9958b973e3e43d3f31c1dfea8a5ead19970c96516c64388668f50c" and d["oldDeployedRunId"]==52131206605 and d["oldDeployedRunAttempt"]==1 and d["oldDeployedControlCommit"]=="5afcdd9453cc669651ac4329fef43e60191e6cd2","missing exact V17 rollback artifact")
    elif mode=="owner-approved-functional-source":
        # The old actual Pages artifact is absent. This alternative intentionally
        # never claims its bytes are known; independent actual legacy route tests
        # plus exact reproducible rollback package and owner acceptance required.
        need(d["oldDeployedArtifactVerified"] is False and d["oldDeployedArtifactUnavailable"] is True and d["priorSourceCommit"]=="d1a2690280489a5850598020297fb0d26b37182d" and d["ownerApprovedFunctionalRollbackNotByteIdentical"] is True and d["functionalRollbackReviewed"] is True and d["functionalRollbackDeliveryMode"]=="reviewed-nondestructive-old-source-workflow-revert-rebuild" and d["oldWorkflowBlobSHA"]=="c75cd6d638e969b87fc909bb28f6c92c65410563" and d["oldWorkflowId"]==276818832 and d["priorDeploymentId"]==8543729727,"unapproved functional rollback alternative")
        for key,env in (("rollbackManifestSHA","APPROVED_ROLLBACK_MANIFEST_SHA"),("rollbackActualLegacyRouteEvidenceSHA","APPROVED_ROLLBACK_LEGACY_ROUTE_EVIDENCE_SHA")):
            expected=os.environ.get(env,"");need(exact_hex(expected,64) and d[key]==expected,"missing independently reviewed rollback evidence")
    else:raise SystemExit("unknown rollback mode")
    for name in ("v17-private-transport.py","verify-current-pages-artifact-v17.py","fetch-private-v17-transport.py"):
        source=pathlib.Path(".github/scripts")/name
        need(d["helperSourceSHAs"][name]==sha(source),"wrong reviewed helper: "+name)

def bind_artifact(meta, run_id, artifact_id, name, digest, control_commit):
    # meta from exact GET artifact ID, exact current run and complete paginated run artifact list.
    a=meta["artifact"]; run=meta["run"]; listed=meta["artifacts"]
    need(type(artifact_id)==int and type(run_id)==int and artifact_id>0 and run_id>0,"invalid IDs")
    current,attempt=current_run();need(run_id==current and run["run_attempt"]==attempt,"wrong current run/attempt")
    need(name==f"github-pages-v18-{current}-{attempt}","wrong immutable attempt artifact name")
    need(a["id"]==artifact_id and a["workflow_run"]["id"]==run_id and a["workflow_run"]["head_sha"]==control_commit,"wrong artifact/run identity")
    need(run["id"]==run_id and run["head_sha"]==control_commit and run["head_repository"]["full_name"]==os.environ["GITHUB_REPOSITORY"],"wrong run")
    need(a["name"]==name and a["expired"] is False and a["digest"]=="sha256:"+digest and exact_hex(digest,64),"wrong name/digest")
    matches=[x for x in listed if x["name"]==name]
    need(len(matches)==1 and matches[0]["id"]==artifact_id and matches[0]["digest"]==a["digest"],"not unique immutable artifact")
def backend(meta_path,run_id,artifact_id,name,digest,control_commit):
    d=protected_record("BACKEND_RECORD_B64","APPROVED_BACKEND_RECORD_SHA"); freshness(d,900)
    need(d["trustModel"]=="independent-protected-environment-record-sha256" and d["actualOwnerGcpEvidenceReviewed"] is True,"missing approved GCP authority evidence")
    bind_artifact(load(meta_path),run_id,artifact_id,name,digest,control_commit)
    need(d["repository"]==os.environ["GITHUB_REPOSITORY"] and d["controlCommit"]==control_commit,"wrong control binding")
    need(d["sourceCommit"]==SOURCE and d["backendCommit"]==BACKEND and d["raw"]==RAW,"wrong release binding")
    current,attempt=current_run();need(d["runId"]==run_id==current and d["runAttempt"]==attempt and d["artifactId"]==artifact_id and d["artifactDigest"]==digest,"wrong artifact/run/attempt attestation")
    need(d["apiOrigin"]=="https://media-api-667670217544.us-central1.run.app" and d["service"]=="media-api" and d["region"]=="us-central1" and d["project"]=="media-library-119506","wrong production service")
    approved=os.environ.get("APPROVED_PRODUCTION_REVISION","")
    need(approved.startswith("media-api-") and d["revision"]==approved and d["servingRevision"]==approved,"wrong/missing actual serving approved revision")
    need(d["effectiveTraffic"]==[{"revision":approved,"percent":100}] and d["actualServingRevisionVerified"] is True and d["actualTrafficVerified"] is True,"actual serving traffic not independently verified at 100% approved revision")
    need(d["readinessHttp"]==200 and d["schemaTables"]==17 and d["catalogObjects"]==66 and d["verifierFiles"]==12,"unready production evidence")
    need(d["schemaDigest"]=="cfba4f661aa6fa3a8e80788f59601ad96a35becc2a9ad52b7d9641673f65bdab","wrong exact schema")
    # Exact expected production catalog and verifier semantic digest will be independently pinned
    # by signed protected control once actual authorized production source is reviewed.
    # Current candidate cannot deploy until these pins exist.
    for k,env in (("catalogDigest","APPROVED_PRODUCTION_CATALOG_SHA"),("verifierDigest","APPROVED_PRODUCTION_VERIFIER_SHA")):
        expected=os.environ.get(env,"")
        need(exact_hex(expected,64) and d[k]==expected,"wrong/missing protected production digest")
    need(d["backendEvidenceProofs"]=={
      "privateV3HttpSmoke":"01e77f8d8c0247ece84a23fedc939134840f884ec5e75d681754edde7d014f6b",
      "runtimeSignerSmoke":"062c26f9c848c68c5776374a9aae394a628c2d9b4d58a6e5e8c0bd6fe97f1006",
      "all66CatalogObjects":"b2719680c038a906ceef5a7466f6eaed22b6c950ce1a9ba08027404bc1bb067b",
      "legacySafeRouteComparison":"0b8ec3cdd3d78fcce29db5e97df8645d4a72d35375277656b1dd2c7f624644ba",
      "migrationActual":"532262a28f7d9487d4cca358a5b08d93d9343bb60e649e836c5a5648b77bfb95"
    },"wrong independently reviewed actual backend evidence")
    need(d["catalogDigest"]=="eed19d753ffdcffbb994e394c89b260016c523b788aaab4cb5ad4fad97b908a0" and d["verifierDigest"]=="7957a71fa17ef8d13352bba875a1c3cba2b0ec9b1549bb9bfb9e55914eb763e0","wrong exact production source digests")
    need(d["productionSignedRangeStatus"]==206 and d["productionSignedRangeBytes"]==1 and d["productionSignerExpirySeconds"]==300 and d["productionSignerCorsVerified"] is True and d["productionAll66ObjectFullSHAVerified"] is True,"wrong actual signer/catalog evidence")
    need(d["productionMissingCredentialStatus"]==401 and d["productionWrongSecretStatus"]==401 and d["productionUnearnedStatus"]==403 and d["productionForeignOriginStatus"]==403,"wrong actual production authorization negatives")
    need(d["localV17EarnedSignedDownloadsEvidenceSHA"]=="fd7200077c345355603b7e53ddf662cc435abcb887bfdb3cccffecac33fe940f" and d["productionFullEarnedJourneyNotClaimed"] is True,"missing exact local earned delivery scope")
    for k in ("storagePrivate","objectMetadataExact","signerLeastPrivilege","corsExistingOrigin","legacyBaselineExact","rollbackVerified","noDirectPatchBypass"):
        need(d[k] is True,"failed/missing actual evidence: "+k)
    need(exact_hex(os.environ.get("APPROVED_PRODUCTION_ACTUAL_EVIDENCE_SHA",""),64) and d["actualEvidenceSHA256"]==os.environ["APPROVED_PRODUCTION_ACTUAL_EVIDENCE_SHA"],"missing exact protected actual production proof")
    # Public readiness is the exact current service, not a substitute for
    # protected actual GCP revision/traffic/schema/catalog/authorization proof.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args):raise RuntimeError("unexpected readiness redirect")
    url=d["apiOrigin"]+"/api/journey/ready"
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    with op.open(urllib.request.Request(url,headers={"Accept":"application/json","Cache-Control":"no-cache"}),timeout=15) as r:
        b=r.read(4097);need(r.status==200 and r.geturl()==url and len(b)<=4096 and r.headers.get_content_type()=="application/json" and "no-store" in r.headers.get("Cache-Control","").lower() and json.loads(b)=={"ok":True,"contract":"journey-v3"},"actual public journey readiness failed")
    print("PROTECTED RELEASE ATTESTATION PASS")

if __name__=="__main__":
    need(exact_hex(os.environ.get("APPROVED_CONTROL_COMMIT",""),40) and os.environ["GITHUB_SHA"]==os.environ["APPROVED_CONTROL_COMMIT"],"wrong protected control commit")
    if len(sys.argv)==5 and sys.argv[1]=="control":
        control(*sys.argv[2:])
    elif len(sys.argv)==8 and sys.argv[1]=="backend":
        _,_,meta,run,artifact,name,digest,commit=sys.argv
        backend(meta,int(run),int(artifact),name,digest,commit)
    else:raise SystemExit("invalid release gate invocation")
