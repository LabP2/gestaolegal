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
