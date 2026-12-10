"""Árvore preguiçosa; cada dono continua usando suas rotas de arquivos/pastas."""
from gestaolegal.exceptions import NotFoundException, ValidationException
from gestaolegal.repositories.anexo_arvore_repository import AnexoArvoreRepository
from gestaolegal.services.anexo_politicas import POLITICAS_ANEXO
from gestaolegal.services.processo_service import ProcessoService
from gestaolegal.utils.request_context import RequestContext


class AnexoArvoreService:
    def __init__(self):
        self.repository = AnexoArvoreRepository()

    @staticmethod
    def resposta(no, itens, total, page):
        return {'no': no, 'itens': itens, 'total': total, 'page': page['page'], 'per_page': page['per_page']}

    def caso(self, caso_id, no, page):
        caso = POLITICAS_ANEXO['caso'].visivel(caso_id)
        if not caso:
            raise NotFoundException(resource='Caso', resource_id=caso_id)
        if no not in ('', 'eventos', 'processos'):
            raise ValidationException('Nó de arquivos inválido', field='no')
        user = RequestContext.get_current_user()
        unidades = RequestContext.get_unidades_visiveis()
        participante = ProcessoService._participante(user)
        if not no:
            itens = []
            for tipo, chave, rotulo in [('evento', 'eventos', 'Eventos'), ('processo', 'processos', 'Processos')]:
                donos = self.repository.donos_do_caso(caso_id, tipo, unidades, participante)
                if tipo == 'processo' and not self.repository.tem_donos(donos):
                    continue
                itens.append({'chave': chave, 'tipo': 'grupo', 'dono': None, 'rotulo': rotulo,
                              'arquivos': self.repository.total_arquivos(tipo, donos),
                              'filhos': True, 'pode_enviar': False})
            return self.resposta(no, itens, len(itens), page)
        tipo = 'evento' if no == 'eventos' else 'processo'
        donos = self.repository.donos_do_caso(caso_id, tipo, unidades, participante)
        rows, contagens, total = self.repository.listar(tipo, donos, page)
        politica = POLITICAS_ANEXO[tipo]
        try:
            ativa = RequestContext.get_unidade_ativa()
        except ValidationException:
            ativa = None
        itens = []
        for row in rows:
            unidade = caso.unidade_id if tipo == 'evento' else row['unidade_id']
            rotulo = ((row['descricao'] or row['tipo'] or f"Evento {row['id']}") if tipo == 'evento'
                      else (row['numero'] or row['identificacao'] or f"Processo {row['id']}"))
            itens.append({'chave': f"{tipo}:{row['id']}", 'tipo': 'dono',
                          'dono': {'tipo': tipo, 'id': row['id']}, 'rotulo': rotulo,
                          'arquivos': contagens.get(row['id'], 0), 'filhos': tipo != 'evento',
                          'pode_enviar': user.urole in politica.papeis_anexam and unidade == ativa,
                          'pode_gerir': unidade == ativa and user.urole in politica.papeis_anexam and (
                              user.urole in politica.papeis_gerem or (tipo == 'evento' and row['id_criado_por'] == user.id))})
        return self.resposta(no, itens, total, page)


    def atendido(self, atendido_id, no, page):
        atendido = POLITICAS_ANEXO['atendido'].visivel(atendido_id)
        if not atendido:
            raise NotFoundException(resource='Atendido', resource_id=atendido_id)
        unidades = RequestContext.get_unidades_visiveis()
        user = RequestContext.get_current_user()
        participante = ProcessoService._participante(user)
        if no.startswith('caso:'):
            segmentos = no.split(':')
            if len(segmentos) not in (2, 3) or not segmentos[1].isascii() or not segmentos[1].isdigit():
                raise ValidationException('Nó de arquivos inválido', field='no')
            caso_id = int(segmentos[1])
            if not self.repository.caso_vinculado(atendido_id, caso_id, unidades):
                raise NotFoundException(resource='Caso', resource_id=caso_id)
            resposta = self.caso(caso_id, segmentos[2] if len(segmentos) == 3 else '', page)
            resposta['no'] = no
            for item in resposta['itens']:
                if item['tipo'] == 'grupo':
                    item['chave'] = f"caso:{caso_id}:{item['chave']}"
            return resposta
        tipos = {'orientacoes': 'orientacao', 'casos': 'caso', 'avulsos': 'processo'}
        if no and no not in tipos:
            raise ValidationException('Nó de arquivos inválido', field='no')
        try:
            ativa = RequestContext.get_unidade_ativa()
        except ValidationException:
            ativa = None
        if not no:
            pessoal = self.repository.donos_do_atendido(atendido_id, 'atendido', unidades)
            itens = [self._dono('atendido', atendido_id, 'Documentos pessoais',
                self.repository.total_arquivos('atendido', pessoal), atendido.unidade_id, ativa, user)]
            for chave, tipo in tipos.items():
                donos = self.repository.donos_do_atendido(atendido_id, tipo, unidades, participante)
                if tipo == 'processo' and not self.repository.tem_donos(donos):
                    continue
                itens.append({'chave': chave, 'tipo': 'grupo', 'dono': None,
                    'rotulo': {'orientacoes': 'Orientações', 'casos': 'Casos', 'avulsos': 'Processos sem caso'}[chave],
                    'arquivos': self.repository.total_arquivos(tipo, donos), 'filhos': True, 'pode_enviar': False})
            return self.resposta(no, itens, len(itens), page)
        tipo = tipos[no]
        donos = self.repository.donos_do_atendido(atendido_id, tipo, unidades, participante)
        rows, contagens, total = self.repository.listar(tipo, donos, page)
        itens = []
        for row in rows:
            rotulo = (row['numero'] or row['identificacao'] or f"Processo {row['id']}") if tipo == 'processo' else f"{POLITICAS_ANEXO[tipo].rotulo} {row['id']}"
            itens.append(self._dono(tipo, row['id'], rotulo, contagens.get(row['id'], 0), row['unidade_id'], ativa, user))
        return self.resposta(no, itens, total, page)

    @staticmethod
    def _dono(tipo, id, rotulo, arquivos, unidade, ativa, user):
        politica = POLITICAS_ANEXO[tipo]
        return {'chave': f'{tipo}:{id}', 'tipo': 'dono', 'dono': {'tipo': tipo, 'id': id},
            'rotulo': rotulo, 'arquivos': arquivos, 'filhos': True,
            'pode_enviar': unidade == ativa and user.urole in politica.papeis_anexam,
            'pode_gerir': unidade == ativa and user.urole in politica.papeis_gerem}
