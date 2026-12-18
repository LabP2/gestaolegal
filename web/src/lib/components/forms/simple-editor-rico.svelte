<script lang="ts" module>
	import type { FormPath } from 'sveltekit-superforms';

	type T = Record<string, unknown>;
	type U = unknown;
</script>

<script lang="ts" generics="T extends Record<string, unknown>, U extends FormPath<T>">
	import * as Form from '#lib/components/ui/form/index.ts';
	import EditorRico from '#lib/components/editor-rico.svelte';
	import type { FieldProps } from 'formsnap';

	let {
		form,
		label,
		name,
		value = $bindable(),
		placeholder,
		rotuloOculto = false
	}: FieldProps<T, U> & {
		label: string;
		value: any;
		placeholder?: string;
		/** Para quando o título do card já diz o nome do campo. */
		rotuloOculto?: boolean;
	} = $props();
</script>

<Form.Field {form} {name}>
	<Form.Control>
		{#snippet children({ props })}
			<Form.Label class={rotuloOculto ? 'sr-only' : ''}>{label}</Form.Label>
			<EditorRico bind:value {...props} {label} {placeholder} />
		{/snippet}
	</Form.Control>
	<Form.FieldErrors />
</Form.Field>
