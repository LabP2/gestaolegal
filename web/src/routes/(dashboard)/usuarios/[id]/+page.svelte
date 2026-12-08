<script lang="ts">
	import Button from '#lib/components/ui/button/button.svelte';
	import InfoCard from '#lib/components/ui/info-card.svelte';
	import PencilIcon from '@lucide/svelte/icons/pencil';
	import KeyIcon from '@lucide/svelte/icons/key';
	import { USER_ROLE_OPTIONS } from '#lib/constants/user-roles.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();

	const { user, me, canView = true, contato, voltarCaso } = $derived(data);

	// #324: só o que serve para contatar a pessoa; nada de CPF, RG, endereço ou nascimento.
	const dadosContato = $derived(
		contato
			? [
					{
						label: 'Papel',
						value: USER_ROLE_OPTIONS.find((o) => o.value === contato.urole)?.label ?? contato.urole
					},
					{ label: 'No caso', value: contato.posicoes.join(', ') },
					{ label: 'Telefone', value: contato.telefone },
					{ label: 'Celular', value: contato.celular },
					{ label: 'Email', value: contato.email },
					...(contato.oab ? [{ label: 'OAB', value: contato.oab }] : [])
				]
			: []
	);
	const isAdmin = $derived(me.urole === 'admin');

	const personalData = $derived([
		{
			label: 'Data de Nascimento',
			value: new Date(user.nascimento).toLocaleDateString('pt-BR', { timeZone: 'UTC' })
		},
		{ label: 'Sexo', value: user.sexo },
		{ label: 'CPF', value: user.cpf },
		{ label: 'RG', value: user.rg },
		{ label: 'Profissão', value: user.profissao },
		{ label: 'OAB', value: user.oab },
		{ label: 'Email', value: user.email }
	]);

	const addressData = $derived([
		{ label: 'Logradouro', value: user.endereco.logradouro },
		{ label: 'Número', value: user.endereco.numero },
		{ label: 'Complemento', value: user.endereco.complemento },
		{ label: 'Bairro', value: user.endereco.bairro },
		{ label: 'CEP', value: user.endereco.cep },
		{ label: 'Cidade', value: user.endereco.cidade },
		{ label: 'Estado', value: user.endereco.estado }
	]);

	const registrationData = $derived([
		{ label: 'Email', value: user.email },
		{
			label: 'Unidades',
			value: user.unidades?.length ? user.unidades.map((unidade) => unidade.nome).join(', ') : null
		},
		{ label: 'Telefone', value: user.telefone },
		{
			label: 'Data de Inclusão',
			value: new Date(user.data_entrada).toLocaleDateString('pt-BR', { timeZone: 'UTC' })
		},
		{
			label: 'Data de Exclusão',
			value: user.data_saida,
			formatter: (value: string) => new Date(value).toLocaleDateString('pt-BR', { timeZone: 'UTC' })
		}
	]);

	const academicData = $derived([{ label: 'Possui bolsa', value: user.bolsista }]);

	const agendaAtendimento = $derived([
		{ label: 'Dia da semana e horário do atendimento', value: user.horario_atendimento }
	]);
</script>

<div class="space-y-6">
	{#if canView}
		{@const route = user.id === me.id ? 'eu' : user.id}
		<div class="flex flex-wrap items-center justify-between gap-4">
			<h1 class="text-3xl font-bold tracking-tight break-words">{user.nome}</h1>
			<div class="flex flex-wrap gap-2">
				{#if voltarCaso}
					<Button href={voltarCaso} variant="outline">Voltar ao caso</Button>
				{/if}
				{#if user.id === me.id || isAdmin}
					<Button href={`/usuarios/${route}/alterar-senha`} variant="outline">
						<KeyIcon />
						Alterar Senha
					</Button>
				{/if}
				{#if isAdmin}
					<Button href={`/usuarios/${route}/editar`}>
						<PencilIcon />
						Editar
					</Button>
				{/if}
			</div>
		</div>

		<div class="grid gap-6 md:grid-cols-2">
			<InfoCard title="Dados Pessoais" items={personalData} />
			<InfoCard title="Endereço" items={addressData} />
			<InfoCard title="Dados Cadastrais" items={registrationData} />
			<InfoCard title="Dados Acadêmicos" items={academicData} />
			<InfoCard title="Agenda de Atendimento" items={agendaAtendimento} />
		</div>
	{:else if contato}
		<div class="flex flex-wrap items-center justify-between gap-4">
			<h1 class="text-3xl font-bold tracking-tight break-words">{contato.nome}</h1>
			{#if voltarCaso}
				<Button href={voltarCaso} variant="outline">Voltar ao caso</Button>
			{/if}
		</div>
		<div class="max-w-xl">
			<InfoCard title="Contato" items={dadosContato} />
		</div>
	{:else}
		<p class="text-muted-foreground">
			Você não tem permissão para visualizar usuários. Contate o administrador.
		</p>
	{/if}
</div>
