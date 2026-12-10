<script lang="ts">
	import { aposSalvar } from '#lib/navegacao.ts';
	import BotaoVoltar from '#lib/components/botao-voltar.svelte';
	import {
		EXTENSOES_ACEITAS,
		extensao,
		TAMANHO_MAXIMO
	} from '#lib/components/arquivos/arquivos.ts';
	import AvisoRascunho from '#lib/components/forms/aviso-rascunho.svelte';
	import { usarRascunho } from '#lib/forms/rascunho.svelte.ts';
	import { toast } from 'svelte-sonner';
	import { api } from '#lib/api-client.ts';
	import type { Arquivo } from '#lib/types/index.ts';
	import { mensagemDeErro } from '#lib/utils/erros.ts';
	import { Button } from '#lib/components/ui/button/index.ts';
	import { Input } from '#lib/components/ui/input/index.ts';
	import { Label } from '#lib/components/ui/label/index.ts';
	import { Textarea } from '#lib/components/ui/textarea/index.ts';

	let { arquivo = null }: { arquivo?: Arquivo | null } = $props();

	const isEdit = $derived(!!arquivo);

	let titulo = $state(arquivo?.titulo ?? '');
	let descricao = $state(arquivo?.descricao ?? '');
	let file = $state<File | null>(null);
	let fileInput = $state<HTMLInputElement | null>(null);
	let submitting = $state(false);

	// O arquivo escolhido não entra no rascunho; só título e descrição.
	const rascunho = usarRascunho({
		nome: `arquivo:${arquivo?.id ?? 'novo'}`,
		ler: () => ({ titulo, descricao }),
		restaurar: (dados) => {
			titulo = dados.titulo ?? titulo;
			descricao = dados.descricao ?? descricao;
		}
	});

	const TITULO_MAX = 150;
	const DESCRICAO_MAX = 8000;

	function onFileChange(e: Event) {
		file = (e.currentTarget as HTMLInputElement).files?.[0] ?? null;
	}

	async function handleSubmit(e: SubmitEvent) {
		e.preventDefault();
		if (submitting) return;
		try {
			if (!titulo.trim()) return toast.error('Informe o título do arquivo');
			if (titulo.trim().length > TITULO_MAX)
				return toast.error(`O título deve ter no máximo ${TITULO_MAX} caracteres`);
			if (descricao.length > DESCRICAO_MAX)
				return toast.error(`A descrição deve ter no máximo ${DESCRICAO_MAX} caracteres`);
			if (!isEdit && !file) return toast.error('Você precisa adicionar um arquivo');
			if (file && !EXTENSOES_ACEITAS.includes(extensao(file.name)))
				return toast.error(`Tipo não aceito. Aceitos: ${EXTENSOES_ACEITAS.join(', ')}`);
			if (file && file.size > TAMANHO_MAXIMO)
				return toast.error('O arquivo excede o tamanho máximo de 100 MB');

			const fd = new FormData();
			fd.append('titulo', titulo.trim());
			fd.append('descricao', descricao);
			if (file) fd.append('arquivo', file);

			submitting = true;
			const salvo = isEdit
				? await api.put<Arquivo>(`arquivo/${arquivo!.id}`, fd, { headers: {} })
				: await api.post<Arquivo>('arquivo/', fd, { headers: {} });
			rascunho.apagar();
			toast.success(isEdit ? 'Arquivo editado' : 'Arquivo adicionado');
			await aposSalvar(`/arquivos/${salvo.id}`);
		} catch (err) {
			toast.error(mensagemDeErro(err, 'Erro ao salvar arquivo'));
		} finally {
			if (fileInput) fileInput.value = '';
			file = null;
			submitting = false;
		}
	}
</script>

<form onsubmit={handleSubmit} class="space-y-6">
	<AvisoRascunho {rascunho} />
	<div class="space-y-2">
		<Label for="arquivo-titulo">Título *</Label>
		<Input
			id="arquivo-titulo"
			bind:value={titulo}
			maxlength={TITULO_MAX}
			placeholder="Ex.: Regimento interno"
		/>
	</div>

	<div class="space-y-2">
		<Label for="arquivo-descricao">Descrição</Label>
		<Textarea
			id="arquivo-descricao"
			bind:value={descricao}
			rows={5}
			maxlength={DESCRICAO_MAX}
			placeholder="Descreva o conteúdo do arquivo (opcional)"
		/>
	</div>

	<div class="space-y-2">
		<Label for="arquivo-file">{isEdit ? 'Substituir arquivo' : 'Arquivo *'}</Label>
		<Input
			id="arquivo-file"
			bind:ref={fileInput}
			disabled={submitting}
			type="file"
			accept={EXTENSOES_ACEITAS.join(',')}
			onchange={onFileChange}
		/>
		<p class="text-sm text-muted-foreground">
			{#if isEdit && arquivo}
				Arquivo atual: <span class="font-medium">{arquivo.nome}</span>. Envie um novo apenas se
				quiser substituí-lo.
			{/if}
			Tipos aceitos: {EXTENSOES_ACEITAS.join(', ')}. Até 100 MB por arquivo.
		</p>
	</div>

	<p class="text-sm text-muted-foreground">
		Os arquivos são verificados por antivírus antes de serem salvos.
	</p>
	<div class="flex justify-end gap-2">
		<BotaoVoltar
			padrao={isEdit && arquivo ? `/arquivos/${arquivo.id}` : '/arquivos'}
			onclick={() => rascunho.apagar()}
		>
			Cancelar
		</BotaoVoltar>
		<Button type="submit" disabled={submitting} aria-live="polite">
			{submitting
				? file
					? 'Verificando antivírus…'
					: 'Salvando...'
				: isEdit
					? 'Salvar'
					: 'Cadastrar'}
		</Button>
	</div>
</form>
