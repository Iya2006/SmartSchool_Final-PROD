'use client';

/**
 * Vérification publique d'un bulletin — page ouverte par le QR code imprimé
 * sur chaque bulletin « Format Zénith » (voir
 * backend/app/core/verification_bulletin.py). Accessible SANS compte : un
 * établissement supérieur, un employeur ou un parent doit pouvoir s'assurer
 * qu'un bulletin présenté est bien celui que l'école a émis.
 *
 * LES INFORMATIONS VIENNENT DU SERVEUR, PAS DU QR. Un faux bulletin ne peut
 * donc pas « fabriquer » sa propre preuve : le QR ne porte qu'un identifiant
 * et une signature, et c'est le serveur qui dit ce que le bulletin contient.
 *
 * On n'affiche QUE ce qui est déjà imprimé sur la feuille que le porteur
 * tient en main. Ni les notes matière par matière, ni les appréciations, ni
 * les absences, ni rien sur la famille : qui scanne un bulletin ramassé par
 * terre n'apprend rien qu'il n'ait déjà sous les yeux.
 */
import { Suspense, useCallback, useEffect, useRef, useState } from 'react';
import { useSearchParams, useRouter } from 'next/navigation';
import { ShieldCheck, ShieldAlert, ShieldX, Loader2, Search, Award } from 'lucide-react';
import { API_BASE_URL } from '@/lib/api';

type Verification = {
    authentique: boolean;
    ecole?: string;
    eleve?: string;
    matricule?: string;
    classe?: string;
    annee?: string;
    periode?: string;
    moyenne?: number | null;
    rang?: number | null;
    effectif?: number | null;
    distinction?: string;
};

/** Le code est imprimé en majuscules avec des tirets ; un téléphone met
 * volontiers des minuscules, ou remplace « - » par un tiret typographique
 * (–, —) quand on le recopie d'un message : le serveur ne le reconnaîtrait pas. */
const normaliserCode = (code: string) =>
    code.trim().toUpperCase().replace(/[‐-―−﹘﹣－]/g, '-');

/** Virgule décimale, comme sur le bulletin. Un « 15.00 » à l'anglaise sur une
 * page de vérification guinéenne fait douter de la page elle-même. */
const formaterMoyenne = (v?: number | null) =>
    v === null || v === undefined ? '—' : v.toFixed(2).replace('.', ',');

/** La couleur suit la distinction, comme sur la feuille : or, vert, bleu, ou
 * gris neutre. Les mots de refus se cherchent EN PREMIER — « Tableau
 * d'honneur refusé pour mauvaise conduite » contient « tableau d'honneur », et
 * reconnu dans le mauvais ordre il passerait pour une récompense. */
function couleurDistinction(distinction?: string): string {
    const t = (distinction || '').toLowerCase()
        .normalize('NFD').replace(/[\u0300-\u036f]/g, '');
    if (!t) return '#44505F';
    if (/refus|blame|avertissement|sanction|exclusion/.test(t)) return '#44505F';
    if (t.includes('felicitation')) return '#8A6A00';
    if (t.includes('encouragement')) return '#14603C';
    if (t.includes('tableau') || t.includes('honneur')) return '#15366B';
    return '#44505F';
}

function Ligne({ libelle, valeur, fort }: { libelle: string; valeur: React.ReactNode; fort?: boolean }) {
    return (
        <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, padding: '9px 0', borderTop: '1px solid #eef2f7' }}>
            <span style={{ color: '#64748b', fontSize: 13.5 }}>{libelle}</span>
            <span style={{ color: '#0f172a', fontSize: 14, fontWeight: fort ? 800 : 600, textAlign: 'right', overflowWrap: 'anywhere' }}>{valeur}</span>
        </div>
    );
}

function Verifier() {
    const params = useSearchParams();
    const router = useRouter();
    const b = params.get('b') || '';
    const c = params.get('c') || '';
    const [etat, setEtat] = useState<'saisie' | 'chargement' | 'resultat' | 'erreur'>(b && c ? 'chargement' : 'saisie');
    const [resultat, setResultat] = useState<Verification | null>(null);
    const [identifiant, setIdentifiant] = useState(b);
    const [code, setCode] = useState(c);
    // 429 : la route publique est limitée par réseau (30/min). « Le serveur ne
    // répond pas » enverrait vérifier sa connexion quelqu'un qui doit attendre.
    const [tropDeRequetes, setTropDeRequetes] = useState(false);
    // Numéro de la dernière vérification lancée : une réponse plus ancienne
    // qui arrive après coup (réseau lent, deux bulletins vérifiés de suite)
    // est ignorée, sinon elle afficherait le verdict d'un AUTRE bulletin.
    const derniereRequete = useRef(0);

    const verifier = useCallback(async (id: string, cod: string) => {
        const requete = ++derniereRequete.current;
        setEtat('chargement');
        try {
            const url = `${API_BASE_URL}/api/public/bulletins/verifier?${new URLSearchParams({ b: id.trim(), c: normaliserCode(cod) })}`;
            const res = await fetch(url, { headers: { Accept: 'application/json' } });
            if (requete !== derniereRequete.current) return;
            if (res.status === 429) {
                setTropDeRequetes(true);
                setEtat('erreur');
                return;
            }
            if (!res.ok) throw new Error(String(res.status));
            const donnees: Verification = await res.json();
            if (requete !== derniereRequete.current) return;
            setResultat(donnees);
            setEtat('resultat');
        } catch {
            if (requete !== derniereRequete.current) return;
            setTropDeRequetes(false);
            setEtat('erreur');
        }
    }, []);

    useEffect(() => {
        if (b && c) verifier(b, c);
    }, [b, c, verifier]);

    // Une seule requête par envoi : si l'adresse change, c'est l'effet
    // ci-dessus qui vérifie ; appeler aussi `verifier` ici en lancerait une
    // seconde, qui compterait double dans la limite de 30/min.
    const soumettre = (e: React.FormEvent) => {
        e.preventDefault();
        const id = identifiant.trim();
        const cod = normaliserCode(code);
        if (id === b && cod === c) verifier(id, cod);
        else router.replace(`/verifier-bulletin?${new URLSearchParams({ b: id, c: cod })}`);
    };

    const teinte = couleurDistinction(resultat?.distinction);

    return (
        <div style={{ minHeight: '100vh', background: 'linear-gradient(180deg, #f1f5f9 0%, #e2e8f0 100%)', padding: '28px 16px', fontFamily: 'Inter, system-ui, -apple-system, sans-serif' }}>
            <div style={{ maxWidth: 520, margin: '0 auto' }}>
                <p style={{ textAlign: 'center', margin: '0 0 16px', fontSize: 12, fontWeight: 800, letterSpacing: '0.25em', color: '#475569' }}>VÉRIFICATION DE BULLETIN</p>

                {etat === 'chargement' && (
                    <div style={{ background: '#fff', borderRadius: 18, padding: 40, textAlign: 'center', boxShadow: '0 10px 30px rgba(15,23,42,0.08)' }}>
                        <Loader2 size={34} color="#64748b" style={{ animation: 'spin 1s linear infinite' }} />
                        <p style={{ color: '#64748b', margin: '12px 0 0' }}>Vérification en cours…</p>
                    </div>
                )}

                {etat === 'erreur' && (
                    <div style={{ background: '#fff', borderRadius: 18, padding: 28, textAlign: 'center', boxShadow: '0 10px 30px rgba(15,23,42,0.08)' }}>
                        <ShieldAlert size={44} color="#d97706" />
                        <h1 style={{ fontSize: 19, margin: '10px 0 6px' }}>Vérification impossible pour le moment</h1>
                        <p style={{ color: '#64748b', margin: 0, fontSize: 14 }}>
                            {tropDeRequetes
                                ? 'Trop de vérifications depuis ce réseau, patientez une minute.'
                                : 'Le serveur ne répond pas. Vérifiez votre connexion et réessayez.'}
                        </p>
                        <button onClick={() => verifier(identifiant, code)} style={{ marginTop: 16, padding: '10px 20px', borderRadius: 10, border: 'none', background: '#1e3a8a', color: '#fff', fontWeight: 700, cursor: 'pointer' }}>Réessayer</button>
                    </div>
                )}

                {etat === 'resultat' && resultat && !resultat.authentique && (
                    <div style={{ background: '#fff', borderRadius: 18, overflow: 'hidden', boxShadow: '0 10px 30px rgba(15,23,42,0.08)' }}>
                        <div style={{ background: '#dc2626', color: '#fff', padding: '22px 20px', textAlign: 'center' }}>
                            <ShieldX size={46} />
                            <h1 style={{ fontSize: 21, margin: '8px 0 0' }}>Bulletin non reconnu</h1>
                        </div>
                        <div style={{ padding: 20, fontSize: 14, color: '#334155', lineHeight: 1.55 }}>
                            Aucun bulletin ne correspond à cet identifiant et à ce code de vérification.
                            Le bulletin a peut-être été modifié — une moyenne ou un rang retouché suffit à
                            invalider le code — ou n&apos;a pas été émis par SmartSchool.{' '}
                            <strong>Ne l&apos;acceptez pas comme preuve de résultats</strong> et renseignez-vous
                            auprès de l&apos;établissement.
                        </div>
                    </div>
                )}

                {etat === 'resultat' && resultat?.authentique && (
                    <div style={{ background: '#fff', borderRadius: 18, overflow: 'hidden', boxShadow: '0 10px 30px rgba(15,23,42,0.08)' }}>
                        <div style={{ background: '#059669', color: '#fff', padding: '20px', textAlign: 'center' }}>
                            <ShieldCheck size={44} />
                            <h1 style={{ fontSize: 21, margin: '8px 0 2px' }}>Bulletin authentique</h1>
                            <p style={{ margin: 0, fontSize: 13, opacity: 0.92 }}>
                                Émis par l&apos;établissement ci-dessous et enregistré dans SmartSchool.
                            </p>
                        </div>
                        <div style={{ background: teinte, color: '#fff', padding: '12px 20px', textAlign: 'center' }}>
                            <p style={{ margin: 0, fontWeight: 800, fontSize: 16, textTransform: 'uppercase' }}>{resultat.ecole}</p>
                            {resultat.annee && (
                                <p style={{ margin: '2px 0 0', fontSize: 12, opacity: 0.85 }}>Année scolaire {resultat.annee}</p>
                            )}
                        </div>
                        <div style={{ padding: '16px 20px 20px' }}>
                            <div style={{ textAlign: 'center', marginBottom: 10 }}>
                                <p style={{ margin: 0, fontSize: 12, color: '#64748b' }}>Moyenne générale — {resultat.periode}</p>
                                <p style={{ margin: '2px 0 0', fontSize: 34, fontWeight: 900, color: teinte, fontVariantNumeric: 'tabular-nums' }}>
                                    {formaterMoyenne(resultat.moyenne)}
                                </p>
                                {resultat.distinction && (
                                    <p style={{ margin: '6px 0 0', display: 'inline-flex', alignItems: 'center', gap: 6, background: `${teinte}14`, color: teinte, border: `1px solid ${teinte}40`, borderRadius: 999, padding: '5px 14px', fontSize: 13, fontWeight: 800 }}>
                                        <Award size={15} /> {resultat.distinction}
                                    </p>
                                )}
                            </div>
                            <Ligne libelle="Élève" valeur={resultat.eleve || '—'} fort />
                            <Ligne libelle="Matricule" valeur={resultat.matricule || '—'} />
                            <Ligne libelle="Classe" valeur={resultat.classe || '—'} />
                            <Ligne libelle="Période" valeur={resultat.periode || '—'} />
                            <Ligne
                                libelle="Rang"
                                valeur={resultat.rang
                                    ? `${resultat.rang}${resultat.effectif ? ` sur ${resultat.effectif}` : ''}`
                                    : '—'}
                                fort
                            />
                        </div>
                    </div>
                )}

                {(etat === 'saisie' || etat === 'resultat' || etat === 'erreur') && (
                    <form
                        onSubmit={soumettre}
                        style={{ marginTop: 18, background: '#fff', borderRadius: 16, padding: 18, boxShadow: '0 6px 20px rgba(15,23,42,0.06)' }}
                    >
                        <p style={{ margin: '0 0 10px', fontWeight: 800, fontSize: 14, color: '#0f172a' }}>
                            {etat === 'saisie' ? 'Saisissez les informations du bulletin' : 'Vérifier un autre bulletin'}
                        </p>
                        {/* Ni majuscule automatique, ni correcteur : sur téléphone, ils
                            réécrivaient le code. Le clavier numérique pour l'identifiant. */}
                        <input value={identifiant} onChange={e => setIdentifiant(e.target.value)} placeholder="N° du bulletin (au-dessus du QR)" required
                            inputMode="numeric" autoCorrect="off" spellCheck={false}
                            style={{ width: '100%', boxSizing: 'border-box', padding: '11px 12px', borderRadius: 10, border: '1px solid #cbd5e1', fontSize: 14, marginBottom: 8 }} />
                        <input value={code} onChange={e => setCode(e.target.value)} placeholder="Code de vérification (ex. Q7KD-M2PX-4HZT)" required
                            autoCapitalize="characters" autoCorrect="off" spellCheck={false}
                            style={{ width: '100%', boxSizing: 'border-box', padding: '11px 12px', borderRadius: 10, border: '1px solid #cbd5e1', fontSize: 14, fontFamily: 'ui-monospace, Menlo, monospace', textTransform: 'uppercase' }} />
                        <button type="submit" style={{ marginTop: 10, width: '100%', padding: '11px', borderRadius: 10, border: 'none', background: '#0f172a', color: '#fff', fontWeight: 700, fontSize: 14, cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8 }}>
                            <Search size={16} /> Vérifier
                        </button>
                    </form>
                )}
                <p style={{ textAlign: 'center', fontSize: 11.5, color: '#94a3b8', marginTop: 18 }}>Service de vérification SmartSchool</p>
            </div>
            <style>{`@keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }`}</style>
        </div>
    );
}

export default function VerifierBulletinPage() {
    return (
        <Suspense fallback={null}>
            <Verifier />
        </Suspense>
    );
}
