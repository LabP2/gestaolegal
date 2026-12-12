import FileText from '@lucide/svelte/icons/file-text';
import FileImage from '@lucide/svelte/icons/file-image';
import FileType from '@lucide/svelte/icons/file-type';
import File from '@lucide/svelte/icons/file';
import FileAudio from '@lucide/svelte/icons/file-audio';
import FileVideoCamera from '@lucide/svelte/icons/file-video-camera';

/** Mesmos tipos e teto do servidor (`ASSINATURAS_ANEXO`, `MAX_FILE_SIZE`). */
export const EXTENSOES_ACEITAS = [
	'.pdf',
	'.png',
	'.jpg',
	'.jpeg',
	'.doc',
	'.docx',
	'.odt',
	'.xls',
	'.xlsx',
	'.ods',
	'.pptx',
	'.odp',
	'.rtf',
	'.txt',
	'.tif',
	'.tiff',
	'.bmp',
	'.mp3',
	'.m4a',
	'.ogg',
	'.opus',
	'.mp4'
];
export const TAMANHO_MAXIMO = 100 * 1024 * 1024;

export type Ordem = 'nome' | 'tipo' | 'data' | 'tamanho';

export function extensao(nome: string): string {
	const i = nome.lastIndexOf('.');
	return i > 0 ? nome.slice(i).toLowerCase() : '';
}

export type Preview = 'pdf' | 'imagem' | null;

export function tipoDoArquivo(nome: string) {
	const ext = extensao(nome);
	if (ext === '.pdf') return { rotulo: 'PDF', icone: FileText, preview: 'pdf' as Preview };
	if (['.png', '.jpg', '.jpeg'].includes(ext))
		return { rotulo: 'Imagem', icone: FileImage, preview: 'imagem' as Preview };
	if (['.tif', '.tiff', '.bmp'].includes(ext))
		return { rotulo: 'Imagem', icone: FileImage, preview: null };
	if (['.mp3', '.m4a', '.ogg', '.opus'].includes(ext))
		return { rotulo: 'Áudio', icone: FileAudio, preview: null };
	if (ext === '.mp4') return { rotulo: 'Vídeo', icone: FileVideoCamera, preview: null };
	if (['.doc', '.docx', '.odt', '.rtf'].includes(ext))
		return { rotulo: 'Documento', icone: FileType, preview: null };
	if (['.xls', '.xlsx', '.ods'].includes(ext))
		return { rotulo: 'Planilha', icone: FileType, preview: null };
	if (['.pptx', '.odp'].includes(ext))
		return { rotulo: 'Apresentação', icone: FileType, preview: null };
	if (ext === '.txt') return { rotulo: 'Texto', icone: FileText, preview: null };
	return { rotulo: ext ? ext.slice(1).toUpperCase() : 'Arquivo', icone: File, preview: null };
}

export function formatarTamanho(bytes: number | null | undefined): string {
	if (bytes === null || bytes === undefined) return '';
	if (bytes < 1024) return `${bytes} B`;
	const kb = bytes / 1024;
	if (kb < 1024) return `${Math.round(kb)} KB`;
	return `${(kb / 1024).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} MB`;
}

/** Para busca: sem acento e sem caixa. */
export function chave(texto: string): string {
	return texto
		.normalize('NFD')
		.replace(/\p{Diacritic}/gu, '')
		.toLocaleLowerCase('pt-BR');
}

/** Ordena uma cópia. "data" usa o id (ordem de envio) quando não há data. */
type Ordenavel = { id: number; nome: string; tamanho: number | null };

export function ordenar<T extends Ordenavel>(lista: T[], ordem: Ordem, crescente: boolean): T[] {
	const comparar = (a: T, b: T): number => {
		switch (ordem) {
			case 'tipo':
				return (
					tipoDoArquivo(a.nome).rotulo.localeCompare(tipoDoArquivo(b.nome).rotulo, 'pt-BR') ||
					a.nome.localeCompare(b.nome, 'pt-BR')
				);
			case 'tamanho':
				return (a.tamanho ?? -1) - (b.tamanho ?? -1);
			case 'data':
				return a.id - b.id;
			default:
				return a.nome.localeCompare(b.nome, 'pt-BR', { numeric: true, sensitivity: 'base' });
		}
	};
	return [...lista].sort((a, b) => (crescente ? comparar(a, b) : -comparar(a, b)));
}

/** Motivo para recusar antes de enviar, ou null. O servidor confere de novo. */
export function motivoRecusa(file: { name: string; size: number }): string | null {
	if (!EXTENSOES_ACEITAS.includes(extensao(file.name)))
		return `Tipo não aceito. Aceitos: ${EXTENSOES_ACEITAS.join(', ')}`;
	if (file.size > TAMANHO_MAXIMO) return 'Arquivo acima de 100 MB';
	return null;
}
