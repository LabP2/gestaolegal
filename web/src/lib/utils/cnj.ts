/**
 * Formata no padrão CNJ (`NNNNNNN-DD.AAAA.J.TR.OOOO`) quando o valor tem exatamente
 * 20 dígitos e só pontuação de CNJ; qualquer outro número (antigo, administrativo)
 * volta como veio. Espelha `mascarar_cnj` do backend.
 */
export function formatarCnj<T extends string | null | undefined>(valor: T): T | string {
	if (!valor || /[^\d.\-\s]/.test(valor)) return valor;
	const d = valor.replace(/\D/g, '');
	if (d.length !== 20) return valor;
	return `${d.slice(0, 7)}-${d.slice(7, 9)}.${d.slice(9, 13)}.${d[13]}.${d.slice(14, 16)}.${d.slice(16)}`;
}

/** Máscara CNJ aplicada enquanto se digita; só para campos que aceitam apenas CNJ. */
export function mascararCnjParcial(valor: string): string {
	const d = valor.replace(/\D/g, '').slice(0, 20);
	const separadores: Record<number, string> = { 7: '-', 9: '.', 13: '.', 14: '.', 16: '.' };
	return [...d].map((c, i) => (i in separadores ? separadores[i] + c : c)).join('');
}
