/**
 * Pages ouvertes à TOUS, connectés ou non, sans redirection : les
 * vérifications d'un reçu et d'un bulletin (ouvertes par leur QR code)
 * doivent marcher aussi bien pour un visiteur que pour un membre de l'école
 * déjà connecté qui scanne un document.
 *
 * Partagé entre la garde de navigation (context/AuthContext.tsx) et
 * l'intercepteur 401/403 de lib/api.ts : si l'un des deux l'oubliait, une
 * session expirée (ou un compte parent) renverrait quand même le visiteur
 * vers /login ou vers son portail au lieu de lui montrer la vérification.
 */
export const PAGES_OUVERTES_A_TOUS = ['/verifier-recu', '/verifier-bulletin'];

export function estPageOuverteATous(chemin: string | null | undefined): boolean {
    if (!chemin) return false;
    return PAGES_OUVERTES_A_TOUS.some(p => chemin === p || chemin.startsWith(`${p}/`));
}
