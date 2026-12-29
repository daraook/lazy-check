"""Génère workflow.json (aucun secret dedans : le jeton est dans un identifiant n8n)."""
import json
from pathlib import Path
CRED=dict(httpHeaderAuth=dict(id="veilleJetonLocal",name="Veille : jeton local"))
N,C=[],{}
def bloc(nom,type_,ver,pos,param,**k):
    N.append(dict(id=f"b{len(N):02}",name=nom,type="n8n-nodes-base."+type_,typeVersion=ver,position=pos,parameters=param,**k))
def lien(a,b,sortie=0):
    m=C.setdefault(a,dict(main=[])) ["main"]
    while len(m)<=sortie: m.append([])
    m[sortie].append(dict(node=b,type="main",index=0))
def etape(nom,chemin,pos,corps,secours=False,**k):
    bloc(nom,"httpRequest",4.2,pos,dict(method="POST",url="http://127.0.0.1:8787/etape/"+chemin,authentication="genericCredentialType",genericAuthType="httpHeaderAuth",
        sendBody=True,specifyBody="json",jsonBody="={{ JSON.stringify("+corps+") }}",options=dict(timeout=1800000)),credentials=CRED,**(dict(onError="continueErrorOutput") if secours else {}),**k)
def note(texte,pos,l,h,couleur):
    bloc("Note "+str(sum(n["type"].endswith("stickyNote") for n in N)+1),"stickyNote",1,pos,dict(content=texte,width=l,height=h,color=couleur))
L="$('Lien à traiter').first().json"; ID="{ id: $('1 · Télécharger').first().json.id }"
R=dict(retryOnFail=True,maxTries=2,waitBetweenTries=5000)
bloc("Lien reçu du bot","webhook",2,[0,200],dict(httpMethod="POST",path="veille",authentication="headerAuth",responseMode="lastNode",options={}),credentials=CRED,webhookId="veille-lien-recu")
bloc("Essai à la main","manualTrigger",1,[0,420],{})
bloc("Lien à traiter","set",3.4,[240,300],dict(assignments=dict(assignments=[
    dict(id="a1",name="lien",type="string",value="={{ $json.body?.lien ?? 'https://www.tiktok.com/@compte/video/123' }}"),
    dict(id="a2",name="message",type="number",value="={{ $json.body?.message ?? 0 }}")]),options={}))
etape("1 · Télécharger","recuperer",[480,300],"{ lien: "+L+".lien }",**R)
etape("2 · Transcrire la voix","voix",[720,300],ID)
etape("3 · Lire l'écran","ecran",[960,300],ID)
etape("4 · Rédiger avec ton IA","perso",[1220,140],ID,True)
etape("4 bis · OpenRouter","openrouter",[1220,320],ID,True)
etape("Secours 1 · OpenCode","opencode",[1460,480],ID,True)
etape("Secours 2 · Google Gemini","google",[1700,640],ID,True)
etape("Secours 3 · Fiche brute sans IA","brute",[1940,800],ID,**R)
etape("5 · Vérifier les liens","verifier",[2220,300],ID,**R)
etape("6 · Envoyer sur Telegram","envoyer",[2460,300],"{ id: $('1 · Télécharger').first().json.id, message: "+L+".message }",**R)
lien("Lien reçu du bot","Lien à traiter"); lien("Essai à la main","Lien à traiter"); lien("Lien à traiter","1 · Télécharger")
lien("1 · Télécharger","2 · Transcrire la voix"); lien("2 · Transcrire la voix","3 · Lire l'écran"); lien("3 · Lire l'écran","4 · Rédiger avec ton IA")
lien("4 · Rédiger avec ton IA","5 · Vérifier les liens"); lien("4 · Rédiger avec ton IA","4 bis · OpenRouter",1)
lien("4 bis · OpenRouter","5 · Vérifier les liens"); lien("4 bis · OpenRouter","Secours 1 · OpenCode",1)
lien("Secours 1 · OpenCode","5 · Vérifier les liens"); lien("Secours 1 · OpenCode","Secours 2 · Google Gemini",1)
lien("Secours 2 · Google Gemini","5 · Vérifier les liens"); lien("Secours 2 · Google Gemini","Secours 3 · Fiche brute sans IA",1)
lien("Secours 3 · Fiche brute sans IA","5 · Vérifier les liens"); lien("5 · Vérifier les liens","6 · Envoyer sur Telegram")
note("## Départ\nLe **bot Telegram** envoie ici chaque lien que tu partages.\n\n**Pour essayer** : clique sur *Execute workflow*. Le lien d'essai se change dans *Lien à traiter*.",[-60,-60],480,220,4)
note("## Travail sur ton PC\nChaque bloc appelle une étape du script Python. **Double-clique sur un bloc** après une exécution pour voir ce qui est entré et sorti.\n\nUne vidéo déjà traitée passe en un instant : tout est gardé en cache.",[460,-60],680,220,5)
note("## Rédaction et secours\nChaque bloc a **deux sorties** : *Success* (réussi) et *Error* (en panne).\n\nTon IA (si elle est réglée) → OpenRouter → OpenCode → Google Gemini → fiche brute, sans IA. Tu reçois toujours quelque chose, et une fiche brute est refaite plus tard.",[1200,-60],920,220,3)
note("## Contrôle et envoi\nLes dépôts sont vérifiés sur GitHub avant l'envoi. C'est ce qui rend le résultat fiable.",[2180,-60],480,220,6)
w=dict(id="veilleVideo00001",name="Veille vidéo : un lien → des fiches",active=False,nodes=N,connections=C,settings=dict(executionOrder="v1"),pinData={},meta={})
Path(__file__).with_name("workflow.json").write_text(json.dumps(w,ensure_ascii=False,indent=1))
