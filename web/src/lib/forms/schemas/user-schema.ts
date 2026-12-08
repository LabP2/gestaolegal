import { z } from 'zod/v4';
import {
	USER_ROLE_VALUES,
	GENDER_VALUES,
	MARITAL_STATUS_VALUES,
	YES_NO_VALUES
} from '#lib/constants/index.ts';
import { validateCPF } from '#lib/utils/cpf-validator.ts';

const baseUserFormSchema = z
	.object({
		nome: z
			.string()
			.min(2, 'Nome deve ter pelo menos 2 caracteres')
			.max(60, 'Nome deve ter no máximo 60 caracteres'),

		email: z.email('Email inválido').max(80, 'Email deve ter no máximo 80 caracteres'),

		urole: z.enum(USER_ROLE_VALUES, {
			error: 'Selecione uma função'
		}),

		// Ids vêm como string porque o MultipleSelect trabalha com string[];
		// o formulário converte para número antes de mandar para a API.
		unidade_ids: z.array(z.string()).min(1, 'Selecione ao menos uma unidade'),

		status: z.boolean().default(true),

		rg: z.string().max(18, 'RG deve ter no máximo 18 caracteres'),

		cpf: z
			.string()
			.nonempty('CPF é obrigatório')
			.refine(
				(cpf) => {
					if (!cpf) return true;
					return validateCPF(cpf);
				},
				{
					message: 'CPF inválido'
				}
			),

		oab: z.string().max(30, 'OAB deve ter no máximo 30 caracteres').nullish(),

		sexo: z.enum(GENDER_VALUES, {
			error: 'Selecione o sexo'
		}),

		estado_civil: z.enum(MARITAL_STATUS_VALUES, {
			error: 'Selecione o estado civil'
		}),

		nascimento: z.string().nonempty('Data de nascimento é obrigatória'),

		profissao: z
			.string()
			.min(1, 'Profissão é obrigatória')
			.max(45, 'Profissão deve ter no máximo 45 caracteres'),

		telefone: z.string().nullish(),

		celular: z.string().min(1, 'Telefone celular é obrigatório'),

		logradouro: z
			.string()
			.max(100, 'Logradouro deve ter no máximo 100 caracteres')
			.nonempty('Logradouro é obrigatório'),

		numero: z
			.string()
			.min(1, 'Número é obrigatório')
			.max(8, 'Número deve ter no máximo 8 caracteres'),

		complemento: z.string().max(100, 'Complemento deve ter no máximo 100 caracteres').nullish(),

		bairro: z
			.string()
			.max(100, 'Bairro deve ter no máximo 100 caracteres')
			.nonempty('Bairro é obrigatório'),

		cep: z.string().nonempty('CEP é obrigatório'),

		cidade: z
			.string()
			.max(100, 'Cidade deve ter no máximo 100 caracteres')
			.nonempty('Cidade é obrigatória'),

		estado: z
			.string()
			.max(100, 'Estado deve ter no máximo 100 caracteres')
			.nonempty('Estado é obrigatório'),

		data_entrada: z.string().nonempty('Data de entrada é obrigatória'),
		data_saida: z.string().nullish(),

		bolsista: z
			.boolean({
				error: 'Selecione se é bolsista'
			})
			.default(false),

		matricula: z.string().max(45, 'Matrícula deve ter no máximo 45 caracteres').nullish(),

		horario_atendimento: z
			.string()
			.max(30, 'Horário de atendimento deve ter no máximo 30 caracteres')
			.nullish(),

		suplente: z.string().max(30, 'Suplente deve ter no máximo 30 caracteres').nullish(),

		ferias: z.string().max(150, 'Férias deve ter no máximo 150 caracteres').nullish(),

		cert_atuacao_DAJ: z.enum(YES_NO_VALUES, {
			error: 'Selecione se possui certificado de atuação'
		}),

		obs: z.string().max(1000, 'Observações devem ter no máximo 1000 caracteres').nullish(),

		tipo_bolsa: z.string().max(50, 'Tipo de bolsa deve ter no máximo 50 caracteres').nullish(),

		inicio_bolsa: z.string().nullish(),

		fim_bolsa: z.string().nullish()
	})
	.superRefine((data, ctx) => {
		// Um issue por campo: um path com três nomes vira caminho aninhado e o erro some da tela.
		if (!data.bolsista) return;
		for (const campo of ['tipo_bolsa', 'inicio_bolsa', 'fim_bolsa'] as const) {
			if (!data[campo]) {
				ctx.addIssue({
					code: 'custom',
					message: 'Preencha os campos referentes à bolsa',
					path: [campo]
				});
			}
		}
	});

const passwordSchema = z
	.string()
	.min(8, { message: 'A senha deve ter pelo menos 8 caracteres' })
	.max(20, { message: 'A senha deve ter no máximo 20 caracteres' })
	.refine((password) => /[A-Z]/.test(password), {
		message: 'A senha deve ter pelo menos uma letra maiúscula'
	})
	.refine((password) => /[a-z]/.test(password), {
		message: 'A senha deve ter pelo menos uma letra minúscula'
	})
	.refine((password) => /[0-9]/.test(password), {
		message: 'A senha deve ter pelo menos um número'
	})
	.refine((password) => /[!@#$%^&*]/.test(password), {
		message: 'A senha deve ter pelo menos um símbolo especial'
	});

export const userCreateFormSchema = baseUserFormSchema;
export const userUpdateFormSchema = baseUserFormSchema;

export const userSearchSchema = z.object({
	search: z.string().optional(),
	show_inactive: z.boolean().optional().default(false),
	funcao: z.string().optional()
});

export type UserCreateFormSchema = typeof userCreateFormSchema;
export type UserCreateFormData = z.infer<typeof userCreateFormSchema>;

export type UserUpdateFormSchema = typeof userUpdateFormSchema;
export type UserUpdateFormData = z.infer<typeof userUpdateFormSchema>;

export type UserSearchFormSchema = typeof userSearchSchema;

export type UserSearchFilters = {
	search: string;
	show_inactive: boolean;
	funcao: string;
	somente_unidade_ativa: boolean;
};
