<script lang="ts" module>
	// Mesma lista do backend (gestaolegal/utils/texto_rico.py), que é quem garante a limpeza.
	const URL_PERMITIDA = /^(https?:\/\/|mailto:)/i;

	/** Completa o endereço digitado: e-mail vira mailto:, o resto ganha https://. */
	export function normalizarLink(bruto: string): string | null {
		const url = bruto.trim();
		if (!url) return null;
		if (URL_PERMITIDA.test(url)) return url;
		if (/^[a-z][a-z0-9+.-]*:/i.test(url)) return null; // javascript:, data: etc.
		if (/^[^\s/@]+@[^\s/@]+\.[^\s/@]+$/.test(url)) return `mailto:${url}`;
		return `https://${url}`;
	}
</script>

<script lang="ts">
	import { onMount, untrack } from 'svelte';
	import { Editor } from '@tiptap/core';
	import StarterKit from '@tiptap/starter-kit';
	import { Placeholder } from '@tiptap/extensions';
	import Bold from '@lucide/svelte/icons/bold';
	import Italic from '@lucide/svelte/icons/italic';
	import Underline from '@lucide/svelte/icons/underline';
	import List from '@lucide/svelte/icons/list';
	import ListOrdered from '@lucide/svelte/icons/list-ordered';
	import Heading from '@lucide/svelte/icons/heading-3';
	import Quote from '@lucide/svelte/icons/text-quote';
	import Link from '@lucide/svelte/icons/link';
	import * as Popover from '#lib/components/ui/popover/index.ts';
	import { Button } from '#lib/components/ui/button/index.ts';
	import { Input } from '#lib/components/ui/input/index.ts';
	import { cn } from '#lib/utils.js';

	let {
		value = $bindable(),
		label,
		placeholder = '',
		autofocus = false,
		id,
		class: className = '',
		...attrs
	}: {
		value: string | null | undefined;
		label: string;
		placeholder?: string;
		autofocus?: boolean;
		id?: string;
		class?: string;
		[attr: string]: unknown;
	} = $props();

	let elemento: HTMLDivElement;
	let editor = $state<Editor | null>(null);
	// Muda a cada transação: faz a barra reler o estado do editor.
	let versao = $state(0);
	let linkAberto = $state(false);
	let linkUrl = $state('');
	let linkErro = $state('');

	const htmlAtual = (e: Editor) => (e.isEmpty ? '' : e.getHTML());

	function atributos(): Record<string, string> {
		const saida: Record<string, string> = {
			role: 'textbox',
			'aria-multiline': 'true',
			'aria-label': label,
			class: 'texto-rico min-h-32 px-3 py-2 outline-none'
		};
		if (id) saida.id = id;
		for (const [chave, valor] of Object.entries(attrs)) {
			if (/^(aria-|data-fs-|name$)/.test(chave) && valor != null) saida[chave] = String(valor);
		}
		return saida;
	}

	onMount(() => {
		editor = new Editor({
			element: elemento,
			extensions: [
				StarterKit.configure({
					code: false,
					codeBlock: false,
					strike: false,
					horizontalRule: false,
					heading: { levels: [3] },
					link: {
						openOnClick: false,
						autolink: true,
						defaultProtocol: 'https',
						isAllowedUri: (url) => URL_PERMITIDA.test(url)
					}
				}),
				Placeholder.configure({ placeholder })
			],
			content: value ?? '',
			autofocus: autofocus ? 'end' : false,
			editorProps: { attributes: atributos() },
			// untrack: transação disparada dentro de um $effect não pode virar dependência dele.
			onTransaction: () => untrack(() => versao++),
			onUpdate: ({ editor: e }) => {
				value = htmlAtual(e);
			}
		});
		return () => editor?.destroy();
	});

	// Valor trocado por fora (carga do formulário, rascunho, descartar).
	$effect(() => {
		const novo = value ?? '';
		if (editor && novo !== htmlAtual(editor)) {
			editor.commands.setContent(novo, { emitUpdate: false });
		}
	});

	// aria-invalid e aria-describedby mudam com a validação.
	$effect(() => {
		const a = atributos();
		editor?.setOptions({ editorProps: { attributes: a } });
	});

	function ativo(nome: string, opcoes?: Record<string, unknown>) {
		void versao;
		return editor?.isActive(nome, opcoes) ?? false;
	}

	const botoes = [
		{
			rotulo: 'Negrito (Ctrl+B)',
			icone: Bold,
			nome: 'bold',
			acao: (e: Editor) => e.chain().focus().toggleBold().run()
		},
		{
			rotulo: 'Itálico (Ctrl+I)',
			icone: Italic,
			nome: 'italic',
			acao: (e: Editor) => e.chain().focus().toggleItalic().run()
		},
		{
			rotulo: 'Sublinhado (Ctrl+U)',
			icone: Underline,
			nome: 'underline',
			acao: (e: Editor) => e.chain().focus().toggleUnderline().run()
		},
		{
			rotulo: 'Subtítulo',
			icone: Heading,
			nome: 'heading',
			acao: (e: Editor) => e.chain().focus().toggleHeading({ level: 3 }).run()
		},
		{
			rotulo: 'Lista com marcadores',
			icone: List,
			nome: 'bulletList',
			acao: (e: Editor) => e.chain().focus().toggleBulletList().run()
		},
		{
			rotulo: 'Lista numerada',
			icone: ListOrdered,
			nome: 'orderedList',
			acao: (e: Editor) => e.chain().focus().toggleOrderedList().run()
		},
		{
			rotulo: 'Citação',
			icone: Quote,
			nome: 'blockquote',
			acao: (e: Editor) => e.chain().focus().toggleBlockquote().run()
		}
	];

	function abrirLink(aberto: boolean) {
		linkAberto = aberto;
		if (aberto && editor) {
			linkUrl = editor.getAttributes('link').href ?? '';
			linkErro = '';
		}
	}

	function aplicarLink(evento: SubmitEvent) {
		evento.preventDefault();
		if (!editor) return;
		const href = normalizarLink(linkUrl);
		if (!href) {
			linkErro = 'Use um endereço http, https ou e-mail.';
			return;
		}
		const cadeia = editor.chain().focus().extendMarkRange('link');
		if (editor.state.selection.empty && !editor.isActive('link')) {
			cadeia
				.insertContent({
					type: 'text',
					text: linkUrl.trim(),
					marks: [{ type: 'link', attrs: { href } }]
				})
				.run();
		} else {
			cadeia.setLink({ href }).run();
		}
		linkAberto = false;
	}

	function removerLink() {
		editor?.chain().focus().extendMarkRange('link').unsetLink().run();
		linkAberto = false;
	}
</script>

<div
	class={cn(
		'w-full min-w-0 rounded-md border border-input bg-transparent shadow-xs transition-[color,box-shadow] focus-within:border-ring focus-within:ring-[3px] focus-within:ring-ring/50 has-[[aria-invalid=true]]:border-destructive dark:bg-input/30',
		className
	)}
	data-editor-rico
>
	<div
		role="toolbar"
		aria-label="Formatação de {label}"
		class="flex flex-wrap items-center gap-0.5 border-b border-input p-1"
	>
		<!-- mousedown sem default: o clique não tira o foco do texto nem perde a seleção. -->
		{#each botoes as botao (botao.nome)}
			<Button
				type="button"
				variant="ghost"
				size="icon"
				class={cn('size-8', ativo(botao.nome) && 'bg-accent text-accent-foreground')}
				aria-label={botao.rotulo}
				title={botao.rotulo}
				aria-pressed={ativo(botao.nome)}
				disabled={!editor}
				onmousedown={(e: MouseEvent) => e.preventDefault()}
				onclick={() => editor && botao.acao(editor)}
			>
				<botao.icone aria-hidden="true" />
			</Button>
		{/each}
		<Popover.Root bind:open={() => linkAberto, abrirLink}>
			<Popover.Trigger>
				{#snippet child({ props })}
					<Button
						{...props}
						type="button"
						variant="ghost"
						size="icon"
						class={cn('size-8', ativo('link') && 'bg-accent text-accent-foreground')}
						aria-label="Link"
						title="Link"
						aria-pressed={ativo('link')}
						disabled={!editor}
					>
						<Link aria-hidden="true" />
					</Button>
				{/snippet}
			</Popover.Trigger>
			<Popover.Content
				align="start"
				class="w-80"
				onCloseAutoFocus={(e) => {
					// Volta ao texto, não ao botão: quem digita continua de onde parou.
					e.preventDefault();
					editor?.commands.focus();
				}}
			>
				<form class="space-y-2" onsubmit={aplicarLink}>
					<label for="{id ?? 'editor'}-link" class="text-sm font-medium">Endereço do link</label>
					<Input
						id="{id ?? 'editor'}-link"
						bind:value={linkUrl}
						placeholder="https://… ou e-mail"
						aria-invalid={linkErro ? 'true' : undefined}
						autocomplete="off"
					/>
					{#if linkErro}<p class="text-sm text-destructive">{linkErro}</p>{/if}
					<div class="flex justify-end gap-2">
						{#if ativo('link')}
							<Button type="button" variant="outline" size="sm" onclick={removerLink}>
								Remover link
							</Button>
						{/if}
						<Button type="submit" size="sm">Aplicar</Button>
					</div>
				</form>
			</Popover.Content>
		</Popover.Root>
	</div>
	<div bind:this={elemento} class="max-h-[60vh] overflow-y-auto"></div>
</div>

<style>
	:global([data-editor-rico] .tiptap p.is-editor-empty:first-child::before) {
		content: attr(data-placeholder);
		float: left;
		height: 0;
		pointer-events: none;
		color: var(--muted-foreground);
	}
</style>
