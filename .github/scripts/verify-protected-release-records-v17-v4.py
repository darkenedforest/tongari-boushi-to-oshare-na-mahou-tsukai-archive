"""V2 draft offline verification of independently signed protected release records."""
import datetime as dt, hashlib, json, os, pathlib, re, sys, base64, urllib.request, urllib.error
RAW="c1fd898d70b4b19eacbe87c9d973e486d3aa66617c43ac4e55d6e4d93a9a337f"
SOURCE="fe1be4b831e4add91923270c4e69ce6f9b5a84d0"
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
    need(d["musicProvenanceProofSHA"]=="5c0e061a41e2f7e95554b59064367bca692c5bb348eb358c318c20d25dafa0a1" and d["localTransportProofSHA"]=="e6a453994ef7635e0ed216d569b220c10f7a3e052e3907e4bf66ed27e715f817" and d["transportTarSHA"]=="178bc7b470d24e86cdc70411d8be430df2f6ad2413fdef2e6acb101470f2e66d" and re.fullmatch("[1-9][0-9]*",os.environ.get("APPROVED_V17_TAR_GENERATION","")) and re.fullmatch("[1-9][0-9]*",os.environ.get("APPROVED_V17_PROOF_GENERATION","")) and d["tarGeneration"]==os.environ["APPROVED_V17_TAR_GENERATION"] and d["proofGeneration"]==os.environ["APPROVED_V17_PROOF_GENERATION"],"wrong exact supplied material and private transport")
    private_receipt=os.environ.get("APPROVED_V17_PRIVATE_STAGING_RECEIPT_SHA","");need(private_receipt=="18b3abf22d1a13394e5b8011c53c469d59e9082e9743d011db2be3d041f75f69" and d["privateStagingReceiptSHA"]==private_receipt,"missing actual private staging receipt")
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
    need(d["currentV19CoreEvidence"]=={"sourceCommitProofSHA":"df40e591b223598680ae09cba1c2123409cc4c70134a9e5b11d70fb4f1a000df","sourceStageProofSHA":"b064badce5f445c70df5220b29fa72724fc9cf9c44ed3bc2850622bd40c36bb1","scopedActualProofSHA":"a4ad898c54374c980f40ab89cdd56d4eb05911a8288aa2ccf171e377aa8a6972","innerProofSHA":"f83712adb60c931ab9b3f79aa132e47f3128fb77da194577d0784a09964a54b9","bootMemberAuditSHA":"3e14655d7d21d224a79c92c46367dfacf489b699421935255c34f869a3c42155","bootManifestAuditSHA":"5b6b1e995a75c503b83b1237f841cfc7ac9c2152945b189d17e2b55c4aaf32cc","priorV18PublicExactResponseProofSHA":"61741a04fea48912fd7e61ef0e051017741ab6d99aa6e0841b91c96a28c5c2ce","combinedWheelActualSHA":"ac0e2486b39e9f5e7d3e4f45b12b4592a2b29655f0c8db173dec7ccb1d763f92","fullConsolidatedGameplayRetested":False,"unqualified":["palm graph reroute","exterior pillar","direct view movement and zoom"]},"wrong exact V19 core scoped evidence")
    need(d["currentV20StairEvidence"]=={"sourceStageProofSHA":"e63fd81270ce187d7348f8b0d557da2687b706efe1f361e83dfee0d4dd202cb7","innerProofSHA":"f38fe0b27ee9d6d085e1fd994f964098adba70364660f7297fa2c637d8fc5676","approvedPlanSHA":"179f2ff64d5936a39fec0a0cc3aea54be51d8636c6855c9b282f1ea2560703f3","strictActualSHA":"9828ccfde8432cf53e12d4587a505dcc7c1732ead2a9beabf428e6c067702a17","previousV19PublicExactResponseProofSHA":"26391094844762921e9d2afccde01d9af04c0944175aaf022b505aa7420490dc","unchangedMembers":61039,"unchangedPacks":308,"palmExcluded":True,"fullGameplayRetested":False},"wrong exact V20 scoped direct stair evidence")
    need(d["currentV21MovementEvidence"]=={'sourceStageProofSHA': '2471194989c3668bc2a9312a0b272bb520e3bdee30668219f38d4bde42789288', 'innerProofSHA': '72997705b867dea443fe4c904a666834054f5ffea0413849ddef0e7cb37a3be2', 'approvedPlanSHA': '210ef63ce4027162d8939873442e2fcd4370ff02e2e3c726b93284cd52da0a9d', 'sourceCommitProofSHA': '3e7588176561a755ef9fdd6d42087f0fdff8543b75ce715e2d2e2cdf42677422', 'sourceFreezeProofSHA': '980a138981ce05de7a0d2aff812bbf5daa0aac89707d3b96f9f63787b60caa18', 'actualInputProofSHA': '4871292620370e615c650908fc912eb5171e3c4ff1962d089bc80e7a96626b52', 'pairedABIProofSHA': '29b8be3631b2b3ce2fea1dec39fb418fa44c48834215cfc631dd7d260f822039', 'priorV20PublicExactResponseProofSHA': '39275ced5a4a2dcea42b0c3d24a241fbba3132532a3891ddbf24a99941d7ae1', 'unchangedMembers': 61037, 'unchangedPacks': 308, 'palmExcluded': True, 'exteriorExcluded': True, 'actualPhysicalAndroidRetested': False, 'fullGameplayRetested': False, 'actualModalInterruptRetested': False},"wrong exact V21 scoped movement evidence")
    need(d["currentV22VoiceEvidence"]=={'sourceStageProofSHA': 'b227b7a9b2943ab7baae9f5209d51211fe404a81467c3dc5d043f4816e030921', 'innerProofSHA': '64c39530f4d1d05052495c730af504bd6d6176af786070ec14c0107456d1448f', 'approvedPlanSHA': '5abc09ef92585248905cc1929daaf7ba53740d1f1e9d9e24d1b4c8c4ee8f8442', 'sourceCommitProofSHA': '340466bb6cc9f0ee949c324d38e5c96ee7c5b359c0130cf4e46729b1bc131437', 'actualQualificationProofSHA': 'ae7d034d56d15bf0d2f9e7a5945d9ff07d11169f19ca8f1550def0f45a4add10', 'voiceModuleSHA': 'adc9d4f6d8d076ab55bdf427c07017fd1106b248468877b4ca9126e93d548100', 'priorV21PublicExactResponseProofSHA': '847d800d82dff009b349114c7927233e580063399ef9c4262edc69fdb99c63bf', 'unchangedMembers': 61040, 'unchangedPacks': 308, 'palmExcluded': True, 'exteriorExcluded': True, 'actualPhysicalAndroidRetested': False, 'fullGameplayRetested': False, 'nonmusicalVoiceEvents': 46},"wrong exact V22 scoped voice evidence")
    need(d["currentV23CombinedEvidence"]=={'sourceStageProofSHA': 'e35126a7aee2e908fda6f92d0971f4ce2163a67b8aa2cdab516bfdb89ebd4133', 'innerProofSHA': 'f5f07aad481aaae09d4bb609b15040d058944a19d7a36ba54ffba1d96c2f8a72', 'approvedPlanSHA': '5edc4ea5c4372b1814bb867c2866698aafe090e2840fd09ee8679456c8f2aca9', 'sourceCommitProofSHA': '8a0b7c3b8b59d1c64f8536a3be49ac161715e496e18b446bf1f42f9152d665d2', 'actualQualificationProofSHA': '9b2e8b0556e373866553fb00c7daf8bf8d444e2640f12461eccd0f3b122d8097', 'priorV22PublicExactResponseProofSHA': 'c40631d0c59e9737a5b006b16611341afb5b25c4d07b7d8f810391699d56a9b7', 'changedPathsFromLive': ['_journey-build.json', 'dialogue-draft.mjs', 'game.js', 'game.wasm', 'italian-core-dialogue.mjs', 'italian-dialogue.mjs', 'italian-ui.mjs', 'mobile-field-layout.css', 'mobile-field-touch.mjs', 'native-field-controls.mjs', 'packs/boot-48fa4c6ec63c60b9.pack.gz', 'packs/boot-87e4f45e8cfac484.pack.gz', 'packs/manifest.json', 'preview.js', 'quest-preview.mjs', 'runway-journey.mjs'], 'unchangedMembersFromLive': 61027, 'unchangedPacks': 307, 'bootPackSHA': '48fa4c6ec63c60b9251d92f2c2503f87ff4d22c7d92904b798b7330945ff4167', 'packManifestSHA': '72353fa395d78feecaf249a48b7cf6b19497c45d3a74a30501490896696f95ad', 'removedBootPackSHA': '87e4f45e8cfac484db063e2326566eb2956d3eb744d2e72b47fba44f68b251e1', 'titleShortcutExcluded': True, 'actualPhysicalAndroidRetested': False, 'fullGameplayRetested': False},"wrong exact V23 scoped combined evidence")
    need(d["currentV24TitleEvidence"]=={'sourceStageProofSHA': '8e6fb4ae3eda71340827dd6c90e5a94605e30962d75e9d5a6a5c3b47b76b3401', 'innerProofSHA': '030689beeb092a35b189511b95f8388a5a713c2960e7e593a34a754f25faf4c9', 'approvedPlanSHA': 'b580f7b64e9f57e6f34479cf0c695ad03da3bc9d090191a46f4441c2c65b2d6a', 'sourceCommitProofSHA': '52592c8c11476c83a61b1ccac1d0d363ebc4fdd03cc119b9dfdb312b77aaca86', 'actualQualificationProofSHA': '654614340890b194b3682a1440802a4f1d3c2f4588cea3d38fbc1a532003a827', 'priorV23PublicExactResponseProofSHA': '2c53306f4b6a7768a3fa930ac1c0ba9cf595836271231ae7e8698eda9c1dc2c7', 'changedPaths': ['_journey-build.json', 'game-locale.mjs', 'preview.js', 'quest-patcher.mjs', 'quest-preview.mjs', 'title-patch-menu.mjs', 'title.js'], 'unchangedMembers': 61036, 'unchangedPacks': 308, 'galleryExcluded': True, 'actualPhysicalAndroidRetested': False, 'fullGameplayRetested': False},"wrong exact V24 scoped title evidence")
    need(d["currentV25GalleryEvidence"]=={'sourceStageProofSHA': 'aafddd8633c93615d02e534a2b0db5703fd86c253add20375576be03afc847fe', 'innerProofSHA': '32ad9193080f2207fe5440f4b7f0aec7ab456052d36dd14d77098945caad6f66', 'approvedPlanSHA': '3aceaed6e5184f7098270f7f71eeaf918a4aaadc9f7bbbbc9ab1e1057904e3d1', 'sourceCommitProofSHA': '0ecc57261f37f762363561c626be6e106f78014a8e9047309da0f3c2149dcf70', 'actualQualificationProofSHA': 'a6b92eede26618da90ea819295ca3c9f636550b83d884fc2b16911fbd8cf75c3', 'priorV24PublicExactResponseProofSHA': '750655d6f8d19bb95904d976541be92a35e2def867b5bf42c052a80e199a8613', 'changedPaths': ['_journey-build.json', 'game.js', 'game.wasm', 'italian-dialogue.mjs', 'italian-ui.mjs', 'native-inventory.mjs', 'native-inventory/collection_pass.png', 'packs/manifest.json', 'packs/scene-45-71b7ae5c590de834.pack.gz', 'packs/scene-45-71e06c044fb6955c.pack.gz', 'patch-gallery.mjs', 'quest-map.mjs', 'quest-preview.mjs'], 'unchangedMembers': 61033, 'unchangedPacks': 307, 'nativeInventoryPhysicalCapacity': 15, 'actualPhysicalAndroidRetested': False, 'fullGameplayRetested': False},"wrong exact V25 scoped Gallery evidence")
    need(d["currentV26CollisionEvidence"]=={'sourceStageProofSHA': 'c28faa7e9666c6231be7c946cda4b79225e2bff994a5b35a246cbc7369e8f741', 'innerProofSHA': 'e9f1cf5d7e4c5ab821bc2a62e61a4ff126fdc167ba14ff10d5dfbb2bbd46ccb7', 'approvedPlanSHA': 'ea6a6f9b7d2fdedc89707a99d9e51fc61c9ceb1cebfed0f7724f82aefce21dbc', 'sourceCommitProofSHA': 'b04adab85b13f4b018b1a45a276996487ae1740ddc003be304b4bbc77e054d04', 'actualQualificationProofSHA': '6ae6e750cf499313b9f86d88661966be4b766503a10c3f2b5deaf0a290653162', 'priorV25PublicExactResponseProofSHA': '1e3c966e5f515b7e64f1901fc35407d6e57a6233ba79055d895febb56ffa9570', 'changedPaths': ['_journey-build.json', 'game.js', 'game.wasm', 'packs/boot-48fa4c6ec63c60b9.pack.gz', 'packs/boot-5cc4a3f11cb546f8.pack.gz', 'packs/manifest.json'], 'unchangedMembers': 61040, 'unchangedPacks': 307, 'nativeExteriorMainFixtures': True, 'actualPhysicalAndroidRetested': False, 'fullGameplayRetested': False},"wrong exact V26 scoped collision evidence")
    need(d["currentV27TitleEvidence"]=={'sourceStageProofSHA': 'd7b1f3112165ca638c56676aebdf5e54250cfd03c6e72055e07fc183bb0f268b', 'innerProofSHA': '1dcfd68c86bc03e78c06b68481253d386e8a5b3c8597d893bfdda4c4a87a7f31', 'approvedPlanSHA': 'cca2dc348c16572a947427aff3a87cdd6ca4b793d43b6cc17427a414dd3d926f', 'sourceCommitProofSHA': 'a7e29ad048561e7ed5649a635936debad148869c3d39bdd16bb2c692dff79fcf', 'actualQualificationProofSHA': 'e1d8ab3f1d05815922f0bb07ea7c9cfaabd09a39ed3f7e2e30c8699dc39da69e', 'priorV26PublicExactResponseProofSHA': '34c1e2f7b78581ac02e9f1b878a4670a52a0587a6878ddca32ebf5523b695d00', 'changedPaths': ['_journey-build.json', 'index.html', 'title-patch-menu.mjs', 'title-split/g4-main-menu-morning.png'], 'unchangedMembers': 61042, 'unchangedPacks': 308, 'actualBrowserRecords': 120, 'nativeOriginalMenuArt': True, 'actualPhysicalAndroidRetested': False, 'fullGameplayRetested': False},"wrong exact V27 scoped title evidence")
    need(d["currentV28CookieGalleryEvidence"]=={'sourceStageProofSHA': '051c6a669c98aafc5f179794c2ebeacccd7fcb5e4fa10ee9a476f74d13e4d056', 'innerProofSHA': '8ef34fe581863fad70e94e9a268f3e5592c1b6c76708ffe41656094ea0d76486', 'approvedPlanSHA': 'd27966475589a845efd5c16867954640cdb2f0b7f02b2c67644927768797bf21', 'sourceCommitProofSHA': 'dafea02b92f74d5fe50c424dceafe80220f9ddceb6ae7e047a18891928ccdf5a', 'actualQualificationProofSHA': 'b9d8398a5d87c35aa9099c12eb5fe21d96dbc93cecb4fcaad4012c2064620a3c', 'priorV27PublicExactResponseProofSHA': '0657880e419bd73987bfd43c181e32e0507ce488a5857308d705b77ee5e6577d', 'changedPaths': ['_journey-build.json', 'dialogue-draft.mjs', 'italian-core-dialogue.mjs', 'italian-dialogue.mjs', 'italian-ui.mjs', 'mobile-field-layout.css', 'quest-map.mjs', 'quest-preview.mjs', 'quest-reference.mjs'], 'unchangedMembers': 61037, 'unchangedPacks': 308, 'actualBrowserRecords': 56, 'approvedCookieAndGalleryGuidance': True, 'actualPhysicalAndroidRetested': False, 'fullGameplayRetested': False},"wrong exact V28 cookie and gallery guidance evidence")
    mode=d["rollbackMode"]; need(mode=="exact-prior-artifact","V28 update requires exact prior V27 rollback")
    if mode=="exact-prior-artifact":
        need(d["oldDeployedArtifactVerified"] is True and d["oldDeployedArtifactRaw"]=="eb243ba4fc7253807bb2a725548072fd1c4e3faf140436ee292c69a000cc9f75" and d["oldDeployedArtifactId"]==18025078275 and d["oldDeployedArtifactDigest"]=="ba4bf2b7a95a75757154fa64fef8efdfeb3865c968e64606ef267d13bbecc3af" and d["oldDeployedRunId"]==52235206086 and d["oldDeployedRunAttempt"]==1 and d["oldDeployedControlCommit"]=="f8b41035f47083112e8ccca9ed8022e4aa1f6297","missing exact V27 rollback artifact")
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
    need(name==f"github-pages-v28-cookie-gallery-{current}-{attempt}","wrong immutable attempt artifact name")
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
