import api from '@/lib/api';

/**
 * Télécharge ou ouvre un document produit par le serveur.
 *
 * **La subtilité qui justifie ce fichier partagé :** quand on demande un
 * `blob`, le message d'erreur du serveur arrive lui aussi en blob. Sans le
 * relire, un refus explicite — « cet élève n'a pas obtenu le Tableau
 * d'honneur » — n'apparaîtrait nulle part : l'utilisateur cliquerait, rien
 * ne se passerait, et il croirait l'application cassée.
 *
 * Rend le message du serveur, ou `null` si tout s'est bien passé.
 */
export async function ouvrirDocument(
    url: string,
    options: { type?: string; telecharger?: string } = {},
): Promise<string | null> {
    const type = options.type || 'application/pdf';
    try {
        const res = await api.get(url, { responseType: 'blob' });
        const blobUrl = URL.createObjectURL(new Blob([res.data], { type }));
        if (options.telecharger) {
            const a = document.createElement('a');
            a.href = blobUrl;
            a.download = options.telecharger;
            a.click();
        } else {
            window.open(blobUrl, '_blank');
        }
        // Libéré plus tard : révoquer tout de suite couperait l'ouverture
        // dans l'onglet, qui n'a pas encore fini de lire l'adresse.
        setTimeout(() => URL.revokeObjectURL(blobUrl), 60000);
        return null;
    } catch (e: any) {
        let detail: string | undefined;
        try {
            detail = JSON.parse(await e?.response?.data?.text())?.detail;
        } catch {
            /* la réponse n'était pas du JSON : on garde le message d'axios */
        }
        return detail || e?.message || "Le document n'a pas pu être produit.";
    }
}
