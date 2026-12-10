import { ApiException } from '#lib/types/api-response.ts';
import { motivoRecusa } from '#lib/components/arquivos/arquivos.ts';
import { enviarComProgresso } from '#lib/api-client.ts';

/** Cada arquivo confirmado sai da fila; repetir após falha não o duplica. */
export async function enviarAnexosEvento(
	eventoId: number,
	formData: FormData,
	enviados: Set<File>,
	progresso: (texto: string) => void
) {
	for (const arquivo of formData.getAll('arquivos')) {
		if (!(arquivo instanceof File) || !arquivo.name || enviados.has(arquivo)) continue;
		const motivo = motivoRecusa(arquivo);
		if (motivo) throw new ApiException(motivo, 'VALIDATION_ERROR', undefined, 400);
	}
	for (const arquivo of formData.getAll('arquivos')) {
		if (!(arquivo instanceof File) || !arquivo.name || enviados.has(arquivo)) continue;
		const corpo = new FormData();
		corpo.append('arquivo', arquivo);
		await enviarComProgresso(`evento/${eventoId}/arquivos`, corpo, (fracao) =>
			progresso(
				fracao >= 1 ? 'Verificando antivírus…' : `${arquivo.name}: ${Math.round(fracao * 100)}%`
			)
		);
		enviados.add(arquivo);
	}
	progresso('');
}
