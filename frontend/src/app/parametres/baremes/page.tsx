'use client';

/**
 * BARÈMES DU BULLETIN « FORMAT ZÉNITH »
 *
 * Les tranches qui décident de l'appréciation d'une matière, de celle de la
 * conduite et de la distinction imprimée sur la feuille. Jusqu'ici elles
 * n'étaient modifiables qu'en base.
 *
 * DEUX PRÉCAUTIONS, ET ELLES SONT LÀ POUR LA MÊME RAISON
 * ------------------------------------------------------
 * Un barème abîmé ne se voit pas. Un trou entre 13,00 et 13,50 laisse sans
 * appréciation ET sans distinction les seuls élèves dont la moyenne tombe
 * dans cet intervalle : le bulletin sort, les autres élèves sont corrects, et
 * personne ne cherche. D'où :
 *
 *   1. les anomalies affichées EN DIRECT, avant d'enregistrer ;
 *   2. le simulateur, qui montre ce que le barème en cours de saisie
 *      donnerait sur un élève réel.
 *
 * Le serveur reste l'autorité : il revérifie et refuse. Les contrôles d'ici
 * ne servent qu'à éviter d'enregistrer pour apprendre que c'était faux.
 */

import { useState, useEffect, useCallback, useMemo } from 'react';
import { motion } from 'framer-motion';
import {
    Award, Save, Loader2, Plus, Trash2, AlertTriangle, CheckCircle,
    RotateCcw, FlaskConical, Info, X,
} from 'lucide-react';
import SettingsLayout from '@/components/SettingsLayout';
import api from '@/lib/api';
import styles from './Baremes.module.css';

// ─── Types ──────────────────────────────────────────────────────────────
interface Tranche {
    min: number | null;
    max: number | null;
    min_inclus: boolean;
    max_inclus: boolean;
    appreciation: string;
    conduite: string;
    distinction: string;
}

interface BlocCycle {
    tranches: Tranche[];
    seuil_conduite: number;
    comparateur_conduite: string;
    sanction_conduite: string;
    personnalise: boolean;
    echelle: number;
    anomalies: string[];
}

type Cycles = Record<string, BlocCycle>;

// Plus de pastille de couleur par cycle : la feuille ne porte plus la
// couleur de son cycle mais celle de la distinction obtenue. Les laisser ici
// laisserait croire le contraire, à l'endroit même où l'on règle les
// distinctions.
const CYCLES = [
    { id: 'maternelle', label: 'Maternelle' },
    { id: 'primaire',   label: 'Primaire' },
    { id: 'college',    label: 'Collège' },
    { id: 'lycee',      label: 'Lycée' },
] as const;

/** Ce que le serveur écrit quand l'école n'a rien saisi. Le libellé nomme ce
 * que l'élève PERD, parce que c'est l'information utile pour la famille : il
 * avait la moyenne, c'est sa conduite qui l'a privé du tableau d'honneur. */
const SANCTION_PAR_DEFAUT = "Tableau d'honneur refusé pour mauvaise conduite";

/** Les teintes de `bulletin_zenith.COULEURS_DISTINCTION`, pour montrer ici la
 * couleur que prendra réellement la feuille. */
const TEINTES = {
    FELICITATIONS: '#8A6A00',
    ENCOURAGEMENTS: '#14603C',
    TABLEAU: '#15366B',
    NEUTRE: '#44505F',
} as const;

/** Miroir de `couleurs_de_la_distinction`. Les mots de refus se cherchent EN
 * PREMIER : « Tableau d'honneur refusé pour mauvaise conduite » contient
 * « tableau d'honneur », et dans le mauvais ordre une sanction prendrait la
 * couleur d'une récompense. */
function teinteDistinction(distinction?: string): string {
    const t = (distinction || '').toLowerCase()
        .normalize('NFD').replace(/[\u0300-\u036f]/g, '');
    if (!t) return TEINTES.NEUTRE;
    if (/refus|blame|avertissement|sanction|exclusion/.test(t)) return TEINTES.NEUTRE;
    if (t.includes('felicitation')) return TEINTES.FELICITATIONS;
    if (t.includes('encouragement')) return TEINTES.ENCOURAGEMENTS;
    if (t.includes('tableau') || t.includes('honneur')) return TEINTES.TABLEAU;
    return TEINTES.NEUTRE;
}

type ToastState = { msg: string; type: 'success' | 'error' } | null;

// ─── Miroir des règles du serveur ───────────────────────────────────────
// Mêmes contrôles que `verifier_coherence` côté backend. Dupliqué à dessein :
// sans eux, la direction découvrirait le problème au moment d'enregistrer.
// Le serveur refuse de toute façon — ceci ne fait que le dire plus tôt.
function anomaliesDuBareme(tranches: Tranche[]): string[] {
    const anomalies: string[] = [];
    if (!tranches.length) return ['Le barème est vide.'];

    const rangees = [...tranches].sort((a, b) => (a.min ?? -1e9) - (b.min ?? -1e9));

    rangees.forEach((t, i) => {
        if (t.min !== null && t.max !== null && t.min >= t.max) {
            anomalies.push(`Tranche ${i + 1} : la borne basse (${t.min}) n'est pas sous la borne haute (${t.max}).`);
        }
        if (!t.appreciation.trim()) {
            anomalies.push(`Tranche ${i + 1} : aucune appréciation de travail — la case sortirait vide sur le bulletin.`);
        }
    });

    for (let i = 0; i < rangees.length - 1; i++) {
        const fin = rangees[i].max;
        const debut = rangees[i + 1].min;
        if (fin === null) {
            anomalies.push(`Tranche ${i + 1} : une tranche sans borne haute doit être la dernière.`);
            continue;
        }
        if (debut === null) continue;
        if (debut > fin) {
            anomalies.push(`Trou entre ${fin} et ${debut} : une moyenne dans cet intervalle n'aurait aucune appréciation.`);
        } else if (debut < fin) {
            anomalies.push(`Chevauchement entre ${debut} et ${fin} : une moyenne y tomberait dans deux tranches.`);
        } else if (rangees[i].max_inclus && rangees[i + 1].min_inclus) {
            anomalies.push(`La valeur ${fin} appartient à deux tranches : une seule des deux bornes peut l'inclure.`);
        } else if (!rangees[i].max_inclus && !rangees[i + 1].min_inclus) {
            anomalies.push(`La valeur ${fin} n'appartient à aucune tranche : une des deux bornes doit l'inclure.`);
        }
    }

    if (rangees.length && rangees[rangees.length - 1].max !== null) {
        anomalies.push("La dernière tranche a une borne haute : une moyenne au-dessus n'aurait aucune appréciation.");
    }
    return anomalies;
}

// Miroir de `tranche_pour` : la tranche où tombe une note.
function trancheDe(tranches: Tranche[], valeur: number | null): Tranche | null {
    if (valeur === null || Number.isNaN(valeur)) return null;
    for (const t of tranches) {
        if (t.min !== null) {
            if (t.min_inclus ? valeur < t.min : valeur <= t.min) continue;
        }
        if (t.max !== null) {
            if (t.max_inclus ? valeur > t.max : valeur >= t.max) continue;
        }
        return t;
    }
    return null;
}

// ─── Page ───────────────────────────────────────────────────────────────
export default function BaremesPage() {
    const [cycleActif, setCycleActif] = useState<string>('college');
    const [loading, setLoading] = useState(true);
    const [saving, setSaving] = useState(false);
    const [toast, setToast] = useState<ToastState>(null);

    const [cycles, setCycles] = useState<Cycles>({});
    const [origine, setOrigine] = useState<Cycles>({});
    const [matiereConduite, setMatiereConduite] = useState('');
    const [matiereOrigine, setMatiereOrigine] = useState('');
    const [nomsParDefaut, setNomsParDefaut] = useState<string[]>([]);
    const [comparateurs, setComparateurs] = useState<string[]>(['<', '<=']);

    // Simulateur : une moyenne et une note de conduite, par cycle.
    const [essaiMoyenne, setEssaiMoyenne] = useState('14');
    const [essaiConduite, setEssaiConduite] = useState('10');

    const montrerToast = (msg: string, type: 'success' | 'error' = 'success') => {
        setToast({ msg, type });
        setTimeout(() => setToast(null), type === 'error' ? 9000 : 4000);
    };

    const charger = useCallback(async () => {
        try {
            setLoading(true);
            const res = await api.get('/api/parametrage/baremes-zenith');
            setCycles(JSON.parse(JSON.stringify(res.data.cycles)));
            setOrigine(JSON.parse(JSON.stringify(res.data.cycles)));
            setMatiereConduite(res.data.matiere_conduite || '');
            setMatiereOrigine(res.data.matiere_conduite || '');
            setNomsParDefaut(res.data.matiere_conduite_defaut || []);
            setComparateurs(res.data.comparateurs || ['<', '<=']);
        } catch (e) {
            console.error(e);
            montrerToast('Impossible de charger les barèmes.', 'error');
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => { charger(); }, [charger]);

    const bloc = cycles[cycleActif];
    const blocOrigine = origine[cycleActif];

    const cycleModifie = useMemo(
        () => JSON.stringify(bloc) !== JSON.stringify(blocOrigine),
        [bloc, blocOrigine],
    );
    const matiereModifiee = matiereConduite.trim() !== matiereOrigine.trim();
    const aDesChangements = cycleModifie || matiereModifiee;

    const anomalies = useMemo(
        () => (bloc ? anomaliesDuBareme(bloc.tranches) : []),
        [bloc],
    );

    // ── Édition ──
    const majBloc = (champs: Partial<BlocCycle>) => {
        setCycles(c => ({ ...c, [cycleActif]: { ...c[cycleActif], ...champs } }));
    };

    const majTranche = (index: number, champs: Partial<Tranche>) => {
        setCycles(c => {
            const tranches = c[cycleActif].tranches.map(
                (t, i) => (i === index ? { ...t, ...champs } : t));
            return { ...c, [cycleActif]: { ...c[cycleActif], tranches } };
        });
    };

    const ajouterTranche = () => {
        setCycles(c => {
            const actuelles = c[cycleActif].tranches;
            // La nouvelle ligne démarre où la précédente s'arrête : c'est la
            // suite naturelle, et ça évite de créer un trou par inadvertance.
            const derniere = actuelles[actuelles.length - 1];
            const depart = derniere?.max ?? derniere?.min ?? 0;
            const tranches = [...actuelles, {
                min: depart, max: null, min_inclus: false, max_inclus: true,
                appreciation: '', conduite: '', distinction: '',
            }];
            return { ...c, [cycleActif]: { ...c[cycleActif], tranches } };
        });
    };

    const supprimerTranche = (index: number) => {
        setCycles(c => {
            const tranches = c[cycleActif].tranches.filter((_, i) => i !== index);
            return { ...c, [cycleActif]: { ...c[cycleActif], tranches } };
        });
    };

    const annuler = () => {
        setCycles(JSON.parse(JSON.stringify(origine)));
        setMatiereConduite(matiereOrigine);
    };

    // ── Enregistrement ──
    const enregistrer = async () => {
        if (!bloc) return;
        if (anomalies.length) {
            montrerToast('Corrigez d\'abord les anomalies signalées.', 'error');
            return;
        }
        try {
            setSaving(true);
            if (cycleModifie) {
                await api.put(`/api/parametrage/baremes-zenith/${cycleActif}`, {
                    tranches: bloc.tranches,
                    seuil_conduite: bloc.seuil_conduite,
                    comparateur_conduite: bloc.comparateur_conduite,
                    sanction_conduite: bloc.sanction_conduite,
                });
            }
            if (matiereModifiee) {
                await api.put('/api/parametrage/baremes-zenith/conduite/matiere',
                              { matiere: matiereConduite.trim() });
            }
            await charger();
            montrerToast('Barème enregistré. Les prochains bulletins l\'appliquent.');
        } catch (e: unknown) {
            // Le serveur renvoie les anomalies qu'il a trouvées : on les montre
            // telles quelles plutôt qu'un « erreur » qui n'apprend rien.
            const err = e as { response?: { data?: { detail?: unknown } }; message?: string };
            const detail = err?.response?.data?.detail;
            let texte = err?.message || 'Enregistrement refusé.';
            if (typeof detail === 'string') texte = detail;
            else if (detail && typeof detail === 'object') {
                const d = detail as { message?: string; anomalies?: string[] };
                texte = [d.message, ...(d.anomalies || [])].filter(Boolean).join(' ');
            }
            montrerToast(texte, 'error');
        } finally {
            setSaving(false);
        }
    };

    const revenirAuDefaut = async () => {
        const cycle = CYCLES.find(c => c.id === cycleActif);
        if (!confirm(
            `Revenir au barème Zénith pour le cycle ${cycle?.label} ?\n\n`
            + 'Vos tranches et votre verrou de conduite pour ce cycle seront effacés. '
            + 'Les bulletins déjà imprimés ne changent pas.'
        )) return;
        try {
            setSaving(true);
            await api.delete(`/api/parametrage/baremes-zenith/${cycleActif}`);
            await charger();
            montrerToast(`Cycle ${cycle?.label} revenu au barème Zénith.`);
        } catch (e) {
            console.error(e);
            montrerToast('La réinitialisation a échoué.', 'error');
        } finally {
            setSaving(false);
        }
    };

    // ── Simulation ──
    const essai = useMemo(() => {
        if (!bloc) return null;
        const moyenne = essaiMoyenne === '' ? null : Number(essaiMoyenne);
        const conduite = essaiConduite === '' ? null : Number(essaiConduite);

        const trancheMoyenne = trancheDe(bloc.tranches, moyenne);
        const trancheConduite = trancheDe(bloc.tranches, conduite);

        // Le verrou l'emporte sur la distinction de la moyenne. C'est l'ordre
        // exact du backend : d'abord ce que dit la moyenne, puis la conduite
        // qui peut tout annuler.
        let distinction = trancheMoyenne?.distinction || '';
        let motifVerrou = '';
        if (conduite !== null && !Number.isNaN(conduite)) {
            const bloque = bloc.comparateur_conduite === '<='
                ? conduite <= bloc.seuil_conduite
                : conduite < bloc.seuil_conduite;
            if (bloque) {
                distinction = bloc.sanction_conduite || SANCTION_PAR_DEFAUT;
                motifVerrou = `Conduite ${conduite.toFixed(2).replace('.', ',')} `
                    + `${bloc.comparateur_conduite === '<=' ? '≤' : '<'} `
                    + `${bloc.seuil_conduite.toFixed(2).replace('.', ',')} : le verrou de conduite `
                    + `s'applique et remplace la distinction de la moyenne`
                    + (trancheMoyenne?.distinction ? ` (« ${trancheMoyenne.distinction} »).` : '.');
            }
        }

        return {
            appreciationTravail: trancheMoyenne?.appreciation || '',
            appreciationConduite: trancheConduite?.conduite || '',
            distinction,
            motifVerrou,
            moyenneHorsBareme: moyenne !== null && !Number.isNaN(moyenne) && !trancheMoyenne,
            conduiteHorsBareme: conduite !== null && !Number.isNaN(conduite) && !trancheConduite,
        };
    }, [bloc, essaiMoyenne, essaiConduite]);

    if (loading) {
        return (
            <SettingsLayout title="Barèmes du bulletin Zénith"
                            subtitle="Appréciations, distinctions et verrou de conduite">
                <div className={styles.loaderWrap}>
                    <Loader2 className={styles.spinner} size={40} />
                    <p>Chargement des barèmes…</p>
                </div>
            </SettingsLayout>
        );
    }

    if (!bloc) {
        return (
            <SettingsLayout title="Barèmes du bulletin Zénith"
                            subtitle="Appréciations, distinctions et verrou de conduite">
                <div className={styles.alerteBox}>
                    <AlertTriangle size={18} />
                    <p>Les barèmes n&apos;ont pas pu être chargés. Rechargez la page.</p>
                </div>
            </SettingsLayout>
        );
    }

    const echelle = bloc.echelle;

    return (
        <SettingsLayout title="Barèmes du bulletin Zénith"
                        subtitle="Appréciations, distinctions et verrou de conduite">
            <div className={styles.page}>

                {/* ── Onglets de cycle ── */}
                <div className={styles.tabsNav}>
                    {CYCLES.map(c => (
                        <button key={c.id}
                            className={`${styles.tab} ${cycleActif === c.id ? styles.tabActive : ''}`}
                            onClick={() => setCycleActif(c.id)}>
                            {c.label}
                            {cycles[c.id]?.personnalise && (
                                <span className={styles.tabBadge}>modifié</span>
                            )}
                        </button>
                    ))}
                </div>

                {/* ── Anomalies ── */}
                {anomalies.length > 0 && (
                    <div className={styles.alerteBox}>
                        <AlertTriangle size={18} />
                        <div>
                            <p><strong>Ce barème laisserait des élèves sans appréciation.</strong>{' '}
                            L&apos;enregistrement sera refusé tant que ceci n&apos;est pas corrigé.</p>
                            <ul>{anomalies.map((a, i) => <li key={i}>{a}</li>)}</ul>
                        </div>
                    </div>
                )}

                {/* ── Tranches ── */}
                <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}
                            className={styles.section}>
                    <div className={styles.sectionHeader}>
                        <Award className={styles.sectionIcon} size={24} />
                        <h3>Tranches du cycle {CYCLES.find(c => c.id === cycleActif)?.label}</h3>
                        <span className={styles.sectionSubtitle}>Notes sur {echelle}</span>
                    </div>

                    <div className={styles.infoBox}>
                        <Info size={18} />
                        <p>
                            Chaque ligne couvre un intervalle de notes. Le bouton de borne
                            bascule entre <strong>exclue</strong> ( <code>&lt;</code> ) et{' '}
                            <strong>incluse</strong> ( <code>≤</code> ) : à {(echelle / 2).toFixed(2).replace('.', ',')} pile,
                            c&apos;est lui qui décide de quel côté l&apos;élève tombe.
                            La <strong>dernière ligne doit rester ouverte</strong> (borne haute vide),
                            sinon les meilleurs élèves n&apos;auraient plus de mention.
                            Une distinction laissée vide signifie « aucune mention » — c&apos;est normal
                            au milieu du barème.
                        </p>
                    </div>

                    <div className={styles.tableWrap}>
                        <table className={styles.table}>
                            <thead>
                                <tr>
                                    <th style={{ width: 150 }}>Au-dessus de</th>
                                    <th style={{ width: 150 }}>Jusqu&apos;à</th>
                                    <th>Appréciation du travail</th>
                                    <th>Appréciation de conduite</th>
                                    <th>Distinction / Sanction</th>
                                    <th style={{ width: 40 }} />
                                </tr>
                            </thead>
                            <tbody>
                                {bloc.tranches.map((t, i) => (
                                    <tr key={i}>
                                        <td>
                                            <div className={styles.borne}>
                                                <input type="number" step="0.25" className={styles.num}
                                                    value={t.min ?? ''}
                                                    onChange={e => majTranche(i, {
                                                        min: e.target.value === '' ? null : Number(e.target.value),
                                                    })}
                                                    placeholder="—" />
                                                <button type="button"
                                                    className={`${styles.inclus} ${t.min_inclus ? styles.inclusActif : ''}`}
                                                    title={t.min_inclus
                                                        ? 'Borne incluse : cette note appartient à la tranche'
                                                        : 'Borne exclue : cette note appartient à la tranche précédente'}
                                                    onClick={() => majTranche(i, { min_inclus: !t.min_inclus })}>
                                                    {t.min_inclus ? '≤' : '<'}
                                                </button>
                                            </div>
                                        </td>
                                        <td>
                                            <div className={styles.borne}>
                                                <input type="number" step="0.25" className={styles.num}
                                                    value={t.max ?? ''}
                                                    onChange={e => majTranche(i, {
                                                        max: e.target.value === '' ? null : Number(e.target.value),
                                                    })}
                                                    placeholder="ouverte" />
                                                {t.max === null
                                                    ? <span className={styles.ouverte}>et au-delà</span>
                                                    : (
                                                        <button type="button"
                                                            className={`${styles.inclus} ${t.max_inclus ? styles.inclusActif : ''}`}
                                                            title={t.max_inclus
                                                                ? 'Borne incluse : cette note appartient à la tranche'
                                                                : 'Borne exclue : cette note appartient à la tranche suivante'}
                                                            onClick={() => majTranche(i, { max_inclus: !t.max_inclus })}>
                                                            {t.max_inclus ? '≤' : '<'}
                                                        </button>
                                                    )}
                                            </div>
                                        </td>
                                        <td>
                                            <input type="text" className={styles.txt} value={t.appreciation}
                                                onChange={e => majTranche(i, { appreciation: e.target.value })}
                                                placeholder="Ex : Bon travail" maxLength={60} />
                                        </td>
                                        <td>
                                            <input type="text" className={styles.txt} value={t.conduite}
                                                onChange={e => majTranche(i, { conduite: e.target.value })}
                                                placeholder="Ex : Bonne conduite" maxLength={60} />
                                        </td>
                                        <td>
                                            <input type="text" className={styles.txt} value={t.distinction}
                                                onChange={e => majTranche(i, { distinction: e.target.value })}
                                                placeholder="Aucune mention" maxLength={80} />
                                        </td>
                                        <td>
                                            <button type="button" className={styles.btnIcone}
                                                disabled={bloc.tranches.length <= 1}
                                                title="Supprimer cette tranche"
                                                onClick={() => supprimerTranche(i)}>
                                                <Trash2 size={14} />
                                            </button>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>

                    <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap', alignItems: 'center' }}>
                        <button type="button" className={styles.btnAjouter} onClick={ajouterTranche}>
                            <Plus size={15} /> Ajouter une tranche
                        </button>
                        {bloc.personnalise && (
                            <button type="button" className={styles.btnSecondaire}
                                    onClick={revenirAuDefaut} disabled={saving}>
                                <RotateCcw size={15} /> Revenir au barème Zénith
                            </button>
                        )}
                    </div>
                </motion.div>

                {/* ── Verrou de conduite ── */}
                <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}
                            className={styles.section}>
                    <div className={styles.sectionHeader}>
                        <AlertTriangle className={styles.sectionIcon} size={24} />
                        <h3>Verrou de conduite</h3>
                        <span className={styles.sectionSubtitle}>Il l&apos;emporte sur la moyenne</span>
                    </div>

                    <div className={styles.infoBox}>
                        <Info size={18} />
                        <p>
                            Sous le seuil, la sanction tombe <strong>quelle que soit la moyenne</strong> :
                            un élève à {echelle === 10 ? '8,50' : '17,00'} avec une conduite insuffisante est
                            sanctionné, et c&apos;est tout l&apos;objet de la règle.
                        </p>
                    </div>

                    <div className={styles.fieldsGrid}>
                        <div className={styles.fieldRow}>
                            <label>Seuil de conduite (sur {echelle})</label>
                            <input type="number" step="0.25" min={0} max={echelle} className={styles.num}
                                value={bloc.seuil_conduite}
                                onChange={e => majBloc({ seuil_conduite: Number(e.target.value) })} />
                            <span className={styles.hint}>
                                En dessous — ou à partir — de cette note, la sanction remplace la distinction.
                            </span>
                        </div>
                        <div className={styles.fieldRow}>
                            <label>Le seuil pile</label>
                            <select className={styles.select} value={bloc.comparateur_conduite}
                                    onChange={e => majBloc({ comparateur_conduite: e.target.value })}>
                                {comparateurs.map(c => (
                                    <option key={c} value={c}>
                                        {c === '<='
                                            ? `Sanctionné (conduite ≤ ${bloc.seuil_conduite})`
                                            : `Accepté (sanction si conduite < ${bloc.seuil_conduite})`}
                                    </option>
                                ))}
                            </select>
                            <span className={styles.hint}>
                                À {bloc.seuil_conduite.toFixed(2).replace('.', ',')} exactement, un élève bascule
                                d&apos;un côté ou de l&apos;autre. Ce n&apos;est pas au logiciel d&apos;en décider.
                            </span>
                        </div>
                        <div className={styles.fieldRow}>
                            <label>Sanction appliquée</label>
                            <input type="text" className={styles.txt} value={bloc.sanction_conduite}
                                onChange={e => majBloc({ sanction_conduite: e.target.value })}
                                placeholder={SANCTION_PAR_DEFAUT} maxLength={60} />
                            <span className={styles.hint}>
                                Le mot imprimé dans la case « Distinction / Sanction » du bulletin.
                            </span>
                        </div>
                    </div>
                </motion.div>

                {/* ── Matière de conduite ── */}
                <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}
                            className={styles.section}>
                    <div className={styles.sectionHeader}>
                        <Award className={styles.sectionIcon} size={24} />
                        <h3>Matière de conduite</h3>
                        <span className={styles.sectionSubtitle}>Commune à tous les cycles</span>
                    </div>

                    <div className={styles.fieldRow}>
                        <label>Comment votre école l&apos;appelle</label>
                        <input type="text" className={styles.txt} value={matiereConduite}
                            onChange={e => setMatiereConduite(e.target.value)}
                            placeholder={nomsParDefaut.join(', ')} maxLength={120} />
                        <span className={styles.hint}>
                            C&apos;est cette matière qui commande le verrou ci-dessus, et c&apos;est elle
                            qui s&apos;imprime en dernière ligne du tableau des notes. Reconnue par défaut
                            sous les noms{' '}
                            {nomsParDefaut.map((n, i) => (
                                <span key={n}>
                                    {i > 0 && (i === nomsParDefaut.length - 1 ? ' et ' : ', ')}
                                    <strong>{n}</strong>
                                </span>
                            ))}. Saisissez le vôtre s&apos;il est différent — plusieurs noms séparés
                            par une virgule. Mal reconnue, la matière ne déclenche aucun verrou et
                            personne n&apos;en est averti : les bulletins sortent quand même.
                        </span>
                    </div>
                </motion.div>

                {/* ── Simulateur ── */}
                <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}
                            className={styles.section}>
                    <div className={styles.sectionHeader}>
                        <FlaskConical className={styles.sectionIcon} size={24} />
                        <h3>Essayer sur un élève</h3>
                        <span className={styles.sectionSubtitle}>Avant d&apos;enregistrer</span>
                    </div>

                    <div className={styles.simulateur}>
                        <div className={styles.fieldsGrid} style={{ gridTemplateColumns: '1fr 1fr' }}>
                            <div className={styles.fieldRow}>
                                <label>Moyenne générale</label>
                                <input type="number" step="0.25" min={0} max={echelle} className={styles.num}
                                    value={essaiMoyenne} onChange={e => setEssaiMoyenne(e.target.value)} />
                            </div>
                            <div className={styles.fieldRow}>
                                <label>Note de conduite</label>
                                <input type="number" step="0.25" min={0} max={echelle} className={styles.num}
                                    value={essaiConduite} onChange={e => setEssaiConduite(e.target.value)} />
                            </div>
                        </div>

                        <div className={styles.resultat}>
                            <div className={styles.resultatLigne}>
                                <span className={styles.resultatLabel}>Appréciation du travail</span>
                                <span className={styles.resultatValeur}>
                                    {essai?.appreciationTravail
                                        || <span className={styles.resultatVide}>
                                            {essai?.moyenneHorsBareme ? 'hors barème' : '—'}
                                        </span>}
                                </span>
                            </div>
                            <div className={styles.resultatLigne}>
                                <span className={styles.resultatLabel}>Appréciation de conduite</span>
                                <span className={styles.resultatValeur}>
                                    {essai?.appreciationConduite
                                        || <span className={styles.resultatVide}>
                                            {essai?.conduiteHorsBareme ? 'hors barème' : '—'}
                                        </span>}
                                </span>
                            </div>
                            <div className={styles.resultatLigne}>
                                <span className={styles.resultatLabel}>Distinction / Sanction</span>
                                <span className={`${styles.resultatValeur} ${
                                    essai?.motifVerrou ? styles.resultatSanction
                                        : (essai?.distinction ? styles.resultatHonneur : '')}`}>
                                    {essai?.distinction
                                        || <span className={styles.resultatVide}>aucune mention</span>}
                                </span>
                            </div>
                            <div className={styles.resultatLigne}>
                                <span className={styles.resultatLabel}>Couleur de la feuille</span>
                                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
                                    <span style={{
                                        width: 16, height: 16, borderRadius: 4, flexShrink: 0,
                                        background: teinteDistinction(essai?.distinction),
                                        border: '1px solid rgba(0,0,0,0.12)',
                                    }} />
                                    <span className={styles.resultatValeur}>
                                        {teinteDistinction(essai?.distinction) === TEINTES.FELICITATIONS ? 'Or'
                                            : teinteDistinction(essai?.distinction) === TEINTES.ENCOURAGEMENTS ? 'Vert'
                                            : teinteDistinction(essai?.distinction) === TEINTES.TABLEAU ? 'Bleu'
                                            : 'Gris neutre'}
                                    </span>
                                </span>
                            </div>
                            {essai?.motifVerrou && (
                                <p className={styles.motifVerrou}>{essai.motifVerrou}</p>
                            )}
                        </div>
                    </div>
                </motion.div>

                {/* ── Barre de sauvegarde ── */}
                {aDesChangements && (
                    <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }}
                                className={styles.stickyBar}>
                        <div className={styles.stickyContent}>
                            <div className={styles.stickyLeft}>
                                <span className={styles.stickyDot} />
                                <span className={styles.stickyText}>
                                    {anomalies.length
                                        ? `${anomalies.length} anomalie${anomalies.length > 1 ? 's' : ''} à corriger`
                                        : 'Modifications non enregistrées'}
                                </span>
                            </div>
                            <div className={styles.stickyActions}>
                                <button className={styles.cancelBtn} onClick={annuler} disabled={saving}>
                                    Annuler
                                </button>
                                <button className={styles.saveBtn} onClick={enregistrer}
                                        disabled={saving || anomalies.length > 0}>
                                    {saving
                                        ? <><Loader2 size={16} className={styles.spinner} /> Enregistrement…</>
                                        : <><Save size={16} /> Enregistrer</>}
                                </button>
                            </div>
                        </div>
                    </motion.div>
                )}

                {/* ── Toast ── */}
                {toast && (
                    <motion.div initial={{ opacity: 0, x: 40 }} animate={{ opacity: 1, x: 0 }}
                        className={`${styles.toast} ${toast.type === 'error' ? styles.toastError : ''}`}>
                        {toast.type === 'error' ? <AlertTriangle size={18} /> : <CheckCircle size={18} />}
                        <span>{toast.msg}</span>
                        <button onClick={() => setToast(null)}
                            style={{ background: 'none', border: 'none', color: 'inherit', cursor: 'pointer', padding: 0 }}>
                            <X size={16} />
                        </button>
                    </motion.div>
                )}
            </div>
        </SettingsLayout>
    );
}
