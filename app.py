# app.py - VERSÃO CORRIGIDA E COMPLETA
from agendador import iniciar_agendamento_automatico
from flask import Flask, render_template, request, jsonify, redirect, url_for, flash
from robo_santosbrasil import RoboSantosBrasil
from robo_dpworld import RoboDPWorld
from database import Database
from datetime import datetime, timedelta
from functools import lru_cache
import json
import os
import locale
import requests

# Configurar locale para português
try:
    locale.setlocale(locale.LC_ALL, 'pt_BR.UTF-8')
except locale.Error:
    try:
        locale.setlocale(locale.LC_ALL, 'pt_BR')
    except locale.Error:
        print("⚠️ Locale pt_BR não disponível")

# Decorator para tratamento de erros padrão
def handle_errors(func):
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception as e:
            print(f"❌ Erro em {func.__name__}: {e}")
            import traceback
            traceback.print_exc()
            return render_template('error.html', error=str(e), 
                                total_navios=contar_total_navios_monitorados())
    wrapper.__name__ = func.__name__
    return wrapper

def parsear_data(data_str):
    """Parse data em múltiplos formatos"""
    if not data_str or data_str.strip() in ['N/A', '--', '']:
        return None
    
    data_str = data_str.strip()
    formatos = [
        '%d/%m/%Y %H:%M:%S', '%d/%m/%Y %H:%M',
        '%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M',
        '%d/%m/%Y', '%Y-%m-%d'
    ]
    
    for fmt in formatos:
        try:
            return datetime.strptime(data_str, fmt)
        except ValueError:
            continue
    return None

# Variáveis de cache globais
dados_btp_cache = []
dados_santos_brasil_cache = []
dados_dp_world_cache = []
programacao_atendimentos_cache = {
    'hoje_amanha': {}, 'semana': {}, 'mes_vigente': [], 'mes_posterior': [],
    'mes_vigente_nome': '', 'mes_posterior_nome': '', 'last_update': None
}

app = Flask(__name__)
app.secret_key = os.getenv('FLASK_SECRET_KEY', 'dev_key_123')
db = Database()

# Template filters
@app.template_filter('loads')
def loads_filter(s):
    return json.loads(s)

@app.template_filter('tojson')
def tojson_filter(obj):
    return json.dumps(obj, ensure_ascii=False)

# Helper functions
def contar_total_navios_monitorados():
    """Retorna o total de navios monitorados de forma eficiente"""
    try:
        return len(db.obter_navios_monitorados_cached())
    except Exception:
        return 0

def _validar_dados_navio(imo, nome, terminal, numero_viagem, local_atracacao_manual):
    """Validação consolidada dos dados do navio"""
    erros = []
    
    # Campos obrigatórios básicos
    if not imo: erros.append('Número IMO é obrigatório.')
    if not nome: erros.append('Nome do Navio é obrigatório.')
    if not terminal: erros.append('Terminal de Interesse é obrigatório.')
    
    # Validações específicas por terminal
    if terminal in ['BTP', 'Santos Brasil', 'DP World'] and not numero_viagem:
        erros.append(f'Número de Viagem é obrigatório para {terminal}.')
    elif terminal == 'OUTROS' and not local_atracacao_manual:
        erros.append('Local de Atracação é obrigatório para "Outros".')
    
    return erros

# FUNÇÕES AUXILIARES QUE ESTAVAM FALTANDO
def _filtrar_navios_por_terminal(navios_terminal, dados_site):
    """Filtra navios monitorados nos dados do terminal"""
    dados_filtrados = []
    
    for navio_bd in navios_terminal:
        imo_db, nome_db, numero_viagem_db, terminal, _, _, _, _ = navio_bd
        
        for navio_site in dados_site:
            nome_site = navio_site['nome_navio'].upper().strip()
            nome_db_upper = nome_db.upper().strip()
            
            if nome_db_upper in nome_site or nome_site in nome_db_upper:
                # Verificar correspondência de viagem se existir
                if numero_viagem_db:
                    viagem_site = str(navio_site.get('numero_viagem', '')).upper().strip()
                    viagem_db_clean = str(numero_viagem_db).upper().strip()
                    
                    correspondencia_viagem = (
                        viagem_db_clean in viagem_site or 
                        viagem_site in viagem_db_clean or
                        viagem_site.replace('/', '') == viagem_db_clean.replace('/', '')
                    )
                    
                    if correspondencia_viagem:
                        dados_filtrados.append(navio_site)
                        break
                else:
                    dados_filtrados.append(navio_site)
                    break
    
    return dados_filtrados

def _obter_datas_terminal(nome_navio, numero_viagem_db, terminal_interesse, local_manual):
    """Obtém datas ETB/ETS do terminal correto"""
    nome_navio_upper = nome_navio.upper().strip()
    etb_str, ets_str, local_atracacao = None, None, local_manual or 'N/A'
    
    if terminal_interesse == 'BTP':
        local_atracacao = 'BTP'
        for btp_navio in dados_btp_cache:
            nome_btp_upper = btp_navio.get('nome_navio', '').upper().strip()
            if nome_navio_upper in nome_btp_upper or nome_btp_upper in nome_navio_upper:
                etb_str = btp_navio.get('dt_prev_atrac', 'N/A')
                ets_str = btp_navio.get('dt_prev_saida', 'N/A')
                break
                
    elif terminal_interesse == 'Santos Brasil':
        local_atracacao = 'Santos Brasil'
        for sb_navio in dados_santos_brasil_cache:
            nome_sb_upper = sb_navio.get('nome_navio', '').upper().strip()
            if nome_navio_upper in nome_sb_upper or nome_sb_upper in nome_navio_upper:
                etb_str = sb_navio.get('etb', 'N/A')
                ets_str = sb_navio.get('ets', 'N/A')
                break
                
    elif terminal_interesse == 'DP World':
        local_atracacao = 'DP World'
        for dpw_navio in dados_dp_world_cache:
            nome_dpw_upper = dpw_navio.get('nome_navio', '').upper().strip()
            if nome_navio_upper in nome_dpw_upper or nome_dpw_upper in nome_navio_upper:
                etb_str = dpw_navio.get('chegada', 'N/A')
                ets_str = dpw_navio.get('previsao_saida', 'N/A')
                break
    
    return etb_str, ets_str, local_atracacao

def _is_navio_relevante(etb_dt, ets_dt, today):
    """Verifica se o navio é relevante para programação"""
    if etb_dt and ets_dt:
        return etb_dt.date() >= today or ets_dt.date() >= today
    elif etb_dt:
        return etb_dt.date() >= today
    elif ets_dt:
        return ets_dt.date() >= today
    return False

def _criar_estrutura_atendimento(nome_navio, imo, local_atracacao, etb_str, ets_str, 
                               terminal_interesse, etb_dt, ets_dt, today):
    """Cria estrutura de atendimento para o navio"""
    atendimento = {
        'nome_navio': nome_navio,
        'imo': imo,
        'local_atracacao': local_atracacao or 'N/A',
        'etb': etb_str or 'N/A',
        'ets': ets_str or 'N/A',
        'terminal_fonte': terminal_interesse,
        'etb_datetime': etb_dt,
        'ets_datetime': ets_dt,
        'display_etb': etb_str or 'N/A',
        'sort_key_date': None,
        'priority': 1,
        'status_praticagem': 'Em Navegação'
    }

    # Determinar data de ordenação e prioridade
    if etb_dt and ets_dt:
        if etb_dt.date() < today and ets_dt.date() >= today:
            atendimento['display_etb'] = ''
            atendimento['sort_key_date'] = ets_dt
            atendimento['priority'] = 0
        else:
            atendimento['sort_key_date'] = etb_dt
    elif etb_dt:
        atendimento['sort_key_date'] = etb_dt
    elif ets_dt:
        atendimento['display_etb'] = ''
        atendimento['sort_key_date'] = ets_dt
        atendimento['priority'] = 0
    
    # Consultar status da praticagem
    ultimos_dados = db.obter_ultimos_dados_navio(imo, limite=10)
    status_prioridade = ['atracado', 'manobra', 'movimento', 'fundeado']
    status_labels = ['Atracado', 'Manobras Previstas', 'Movimentos de Navio', 'Fundeado']
    
    for i, tipo in enumerate(status_prioridade):
        for _, tipo_dado, _ in ultimos_dados:
            if tipo_dado == tipo:
                atendimento['status_praticagem'] = status_labels[i]
                return atendimento
    
    return atendimento

def _organizar_atendimentos_por_periodo(todos_atendimentos, now):
    """Organiza atendimentos por período (hoje/amanhã/semana/mês)"""
    today = now.date()
    tomorrow = today + timedelta(days=1)
    
    programacao_hoje_amanha = {
        f"Hoje ({today.strftime('%d/%m/%Y')})": [],
        f"Amanhã ({tomorrow.strftime('%d/%m/%Y')})": []
    }
    
    programacao_semana = {}
    for i in range(2, 9):
        day = today + timedelta(days=i)
        programacao_semana[day.strftime('%A, %d/%m/%Y')] = []
    
    programacao_mes_vigente = []
    programacao_mes_posterior = []

    for navio in todos_atendimentos:
        if not navio.get('sort_key_date'):
            continue
            
        display_date = navio['sort_key_date'].date()

        if display_date == today:
            programacao_hoje_amanha[f"Hoje ({today.strftime('%d/%m/%Y')})"].append(navio)
        elif display_date == tomorrow:
            programacao_hoje_amanha[f"Amanhã ({tomorrow.strftime('%d/%m/%Y')})"].append(navio)
        elif today + timedelta(days=2) <= display_date <= today + timedelta(days=8):
            day_key = display_date.strftime('%A, %d/%m/%Y')
            programacao_semana[day_key].append(navio)
        
        # Mês vigente e posterior
        if navio['sort_key_date'].year == now.year and navio['sort_key_date'].month == now.month:
            programacao_mes_vigente.append(navio)
        
        primeiro_dia_prox_mes = (now.replace(day=1) + timedelta(days=32)).replace(day=1)
        if (navio['sort_key_date'].year == primeiro_dia_prox_mes.year and 
            navio['sort_key_date'].month == primeiro_dia_prox_mes.month):
            programacao_mes_posterior.append(navio)

    # Filtrar dias vazios
    programacao_semana = {k: v for k, v in programacao_semana.items() if v}

    # Nomes dos meses
    mes_vigente_nome = now.strftime('%B de %Y').title()
    primeiro_dia_prox_mes = (now.replace(day=1) + timedelta(days=32)).replace(day=1)
    mes_posterior_nome = primeiro_dia_prox_mes.strftime('%B de %Y').title()

    return {
        'hoje_amanha': programacao_hoje_amanha,
        'semana': programacao_semana,
        'mes_vigente': programacao_mes_vigente,
        'mes_posterior': programacao_mes_posterior,
        'mes_vigente_nome': mes_vigente_nome,
        'mes_posterior_nome': mes_posterior_nome,
        'last_update': now
    }

def _consolidar_programacao_atendimentos():
    """Consolida dados para programação de atendimentos"""
    global dados_btp_cache, dados_santos_brasil_cache, dados_dp_world_cache
    
    navios_monitorados = db.obter_navios_monitorados_cached()
    todos_atendimentos = []
    now = datetime.now()
    today = now.date()

    for navio_db in navios_monitorados:
        if navio_db[7] == 'Sim':  # Pular atendimentos realizados
            continue
            
        atendimento = _processar_navio_atendimento(navio_db, today)
        if atendimento:
            todos_atendimentos.append(atendimento)

    # Ordenar por prioridade e data
    todos_atendimentos.sort(key=lambda x: (x['priority'], x['sort_key_date'] if x.get('sort_key_date') else datetime.max))
    
    return _organizar_atendimentos_por_periodo(todos_atendimentos, now)

def _processar_navio_atendimento(navio_db, today):
    """Processa um navio individual para atendimento"""
    imo, nome_navio, numero_viagem_db, terminal_interesse, local_manual, etb_manual, ets_manual, _ = navio_db
    
    # Buscar ETB/ETS da fonte correta
    etb_str, ets_str, local_atracacao = _obter_datas_terminal(
        nome_navio, numero_viagem_db, terminal_interesse, local_manual
    )
    
    etb_dt, ets_dt = parsear_data(etb_str), parsear_data(ets_str)
    
    # Verificar se o navio é relevante para programação
    if not _is_navio_relevante(etb_dt, ets_dt, today):
        return None
        
    return _criar_estrutura_atendimento(
        nome_navio, imo, local_atracacao, etb_str, ets_str, 
        terminal_interesse, etb_dt, ets_dt, today
    )

# Rotas principais
@app.route('/')
@handle_errors
def index():
    """Página inicial - Dashboard principal"""
    navios = db.obter_navios_monitorados_cached()
    dados_gerais = db.obter_dados_navios_monitorados(100)
    
    # Estruturar dados por tipo
    movimentos, manobras, atracados, fundeados = [], [], [], []
    imos_monitorados = [navio[0] for navio in navios]
    
    for registro in dados_gerais:
        timestamp, tipo, dados_json, nome_navio, terminal = registro
        dados = json.loads(dados_json)
        
        if dados.get('imo', '') in imos_monitorados:
            dados.update({'navio': nome_navio, 'terminal': terminal})
            
            if tipo == 'movimento': movimentos.append(dados)
            elif tipo == 'manobra': manobras.append(dados)
            elif tipo == 'atracado': atracados.append(dados)
            elif tipo == 'fundeado': fundeados.append(dados)
    
    return render_template('index.html', 
                         navios=navios,
                         total_navios=len(navios),
                         movimentos=movimentos[-20:],
                         manobras=manobras[-20:],
                         atracados=atracados[-20:],
                         fundeados=fundeados[-20:],
                         now=datetime.now())

@app.route('/navios', methods=['GET', 'POST'])
@handle_errors
def gerenciar_navios():
    """Gerenciamento de navios monitorados"""
    if request.method == 'POST':
        dados_form = {
            'imo': request.form.get('imo'),
            'nome': request.form.get('nome'),
            'numero_viagem': request.form.get('numero_viagem') or None,
            'terminal': request.form.get('terminal'),
            'local_atracacao_manual': request.form.get('local_atracacao_manual') or None,
            'etb_manual': request.form.get('etb_manual') or None,
            'ets_manual': request.form.get('ets_manual') or None
        }
        
        erros = _validar_dados_navio(
            dados_form['imo'], dados_form['nome'], dados_form['terminal'],
            dados_form['numero_viagem'], dados_form['local_atracacao_manual']
        )
        
        if erros:
            for erro in erros: 
                flash(f'❌ {erro}', 'error')
            return render_template('navios.html', 
                                 navios=db.obter_navios_monitorados_cached(),
                                 total_navios=contar_total_navios_monitorados(),
                                 **dados_form)
        
        if db.adicionar_navio(**dados_form):
            flash(f'✅ Navio {dados_form["nome"]} adicionado com sucesso!', 'success')
            return redirect(url_for('gerenciar_navios'))
        else:
            flash('❌ Erro ao adicionar navio.', 'error')
    
    return render_template('navios.html',
                         navios=db.obter_navios_monitorados_cached(),
                         total_navios=contar_total_navios_monitorados())

@app.route('/navios/remover/<imo>', methods=['POST'])
@handle_errors
def remover_navio(imo):
    """Remove navio do monitoramento"""
    if db.remover_navio(imo):
        flash(f'✅ Navio IMO: {imo} removido!', 'success')
    else:
        flash('❌ Erro ao remover navio.', 'error')
    return redirect(url_for('gerenciar_navios'))

@app.route('/navios/editar/<imo>', methods=['POST'])
@handle_errors
def editar_navio_manual(imo):
    """Edita campos manuais do navio"""
    dados = {
        'local_atracacao_manual': request.form.get('local_atracacao_manual') or None,
        'etb_manual': request.form.get('etb_manual') or None,
        'ets_manual': request.form.get('ets_manual') or None
    }
    
    if db.atualizar_navio_manual(imo, **dados):
        flash(f'✅ Navio IMO: {imo} atualizado!', 'success')
    else:
        flash(f'❌ Erro ao atualizar navio IMO: {imo}.', 'error')
    return redirect(url_for('gerenciar_navios'))

@app.route('/navios/atendimento/<imo>', methods=['POST'])
@handle_errors
def atualizar_atendimento_navio(imo):
    """Atualiza status de atendimento"""
    atendimento = request.form.get('atendimento_realizado')
    if atendimento in ['Sim', 'Não'] and db.atualizar_atendimento_navio(imo, atendimento):
        flash(f'✅ Status atualizado para "{atendimento}"!', 'success')
    else:
        flash('❌ Valor inválido para status.', 'error')
    return redirect(url_for('gerenciar_navios'))

# API Routes
@app.route('/api/coletar-manual', methods=['POST'])
@handle_errors
def coletar_manual():
    """Coleta manual de dados da praticagem"""
    from robo_praticagem import RoboPraticagem
    
    USUARIO = os.getenv('PRATICAGEM_USUARIO')
    SENHA = os.getenv('PRATICAGEM_SENHA')
    
    if not USUARIO or not SENHA:
        return jsonify({'status': 'error', 'message': 'Credenciais não configuradas'})
    
    navios = db.obter_navios_monitorados_cached()
    imos_monitorados = [navio[0] for navio in navios]
    
    robo = RoboPraticagem()
    robo.carregar_navios_monitorados(imos_monitorados)
    robo.iniciar_navegador()
    
    if robo.fazer_login(USUARIO, SENHA):
        dados = robo.extrair_dados_tabelas()
        if dados:
            db.limpar_dados_navios_monitorados()
            registros_salvos = db.salvar_dados_coleta(dados)
            robo.fechar_navegador()
            return jsonify({'status': 'success', 
                          'message': f'Coleta realizada: {registros_salvos} registros'})
    
    robo.fechar_navegador()
    return jsonify({'status': 'error', 'message': 'Falha na coleta'})

@app.route('/status')
def status():
    """Endpoint de status da aplicação"""
    return jsonify({
        'status': 'online',
        'navios_monitorados': contar_total_navios_monitorados(),
        'timestamp': datetime.now().isoformat()
    })

@app.route('/terminais')
@handle_errors
def terminais():
    """Página com dados dos terminais portuários"""
    return render_template('terminais.html', 
                         dados_btp=dados_btp_cache,
                         dados_santos_brasil=dados_santos_brasil_cache,
                         dados_dp_world=dados_dp_world_cache,
                         now=datetime.now(),
                         total_navios=contar_total_navios_monitorados())

# Rotas de coleta dos terminais
@app.route('/api/coletar-btp', methods=['POST'])
def coletar_btp():
    """Coleta dados do BTP"""
    try:
        from robo_btp import RoboBTP
        robo = RoboBTP()
        dados_completos = robo.executar_coleta()
        
        if dados_completos and dados_completos.get('dados'):
            navios_btp = [navio for navio in db.obter_navios_monitorados_cached() 
                         if navio[3] == 'BTP']
            
            if navios_btp:
                dados_filtrados = _filtrar_navios_por_terminal(navios_btp, dados_completos['dados'])
                ordem_status = {'Atracado': 1, 'Previstos': 2, 'Na Barra': 3, 'Desatracado': 4}
                dados_ordenados = sorted(dados_filtrados, key=lambda x: ordem_status.get(x['status'], 5))
                
                global dados_btp_cache
                dados_btp_cache = dados_ordenados
                
                return jsonify({'status': 'success', 
                              'message': f'Coleta BTP: {len(dados_ordenados)} navios encontrados',
                              'dados': dados_ordenados})
        
        return jsonify({'status': 'info', 'message': 'Nenhum dado disponível'})
    
    except Exception as e:
        print(f"❌ Erro em coletar_btp: {e}")
        return jsonify({'status': 'error', 'message': str(e)})

@app.route('/api/coletar-santosbrasil', methods=['POST'])
def coletar_santosbrasil():
    """Coleta dados da Santos Brasil"""
    try:
        robo = RoboSantosBrasil()
        dados_completos = robo.executar_coleta()
        
        if dados_completos and dados_completos.get('dados'):
            navios_sb = [navio for navio in db.obter_navios_monitorados_cached() 
                        if navio[3] == 'Santos Brasil']
            
            if navios_sb:
                dados_filtrados = _filtrar_navios_por_terminal(navios_sb, dados_completos['dados'])
                ordem_status = {'Atracado': 1, 'Na Barra': 2, 'Esperado': 3, 'Desatracado': 4}
                dados_ordenados = sorted(dados_filtrados, key=lambda x: ordem_status.get(x.get('status', ''), 5))
                
                global dados_santos_brasil_cache
                dados_santos_brasil_cache = dados_ordenados
                
                return jsonify({'status': 'success',
                              'message': f'Coleta Santos Brasil: {len(dados_ordenados)} navios encontrados',
                              'dados': dados_ordenados})
        
        return jsonify({'status': 'info', 'message': 'Nenhum dado disponível'})
    
    except Exception as e:
        print(f"❌ Erro em coletar_santosbrasil: {e}")
        return jsonify({'status': 'error', 'message': str(e)})

@app.route('/api/coletar-dpworld', methods=['POST'])
def coletar_dpworld():
    """Coleta dados da DP World"""
    try:
        robo = RoboDPWorld()
        dados_completos = robo.executar_coleta()
        
        if dados_completos and dados_completos.get('dados'):
            navios_dpw = [navio for navio in db.obter_navios_monitorados_cached() 
                         if navio[3] == 'DP World']
            
            if navios_dpw:
                dados_filtrados = _filtrar_navios_por_terminal(navios_dpw, dados_completos['dados'])
                ordem_status = {'Em Operação': 1, 'Previstos': 2, 'Desatracados': 3}
                dados_ordenados = sorted(dados_filtrados, key=lambda x: ordem_status.get(x.get('status', ''), 4))
                
                global dados_dp_world_cache
                dados_dp_world_cache = dados_ordenados
                
                return jsonify({'status': 'success',
                              'message': f'Coleta DP World: {len(dados_ordenados)} navios encontrados',
                              'dados': dados_ordenados})
        
        return jsonify({'status': 'info', 'message': 'Nenhum dado disponível'})
    
    except Exception as e:
        print(f"❌ Erro em coletar_dpworld: {e}")
        return jsonify({'status': 'error', 'message': str(e)})

@app.route('/programacao_atendimentos')
@handle_errors
def programacao_atendimentos():
    """Página de programação de atendimentos"""
    global programacao_atendimentos_cache
    programacao_atendimentos_cache = _consolidar_programacao_atendimentos()
    
    return render_template('programacao_atendimentos.html',
                           programacao_hoje_amanha=programacao_atendimentos_cache['hoje_amanha'],
                           programacao_semana=programacao_atendimentos_cache['semana'],
                           programacao_mes_vigente=programacao_atendimentos_cache['mes_vigente'],
                           programacao_mes_posterior=programacao_atendimentos_cache['mes_posterior'],
                           mes_vigente_nome=programacao_atendimentos_cache['mes_vigente_nome'],
                           mes_posterior_nome=programacao_atendimentos_cache['mes_posterior_nome'],
                           now=programacao_atendimentos_cache['last_update'] or datetime.now(),
                           total_navios=contar_total_navios_monitorados())

@app.route('/api/atualizar_programacao_atendimentos', methods=['POST'])
def atualizar_programacao_atendimentos():
    """Atualiza programação de atendimentos"""
    global dados_btp_cache, dados_santos_brasil_cache, dados_dp_world_cache, programacao_atendimentos_cache
    
    try:
        base_url = 'http://127.0.0.1:5000'
        
        # Coletar dados de todos os terminais
        endpoints = [
            ('/api/coletar-btp', 'BTP'),
            ('/api/coletar-santosbrasil', 'Santos Brasil'),
            ('/api/coletar-dpworld', 'DP World')
        ]
        
        for endpoint, nome in endpoints:
            try:
                response = requests.post(f"{base_url}{endpoint}")
                if response.status_code == 200:
                    print(f"✅ {nome}: Coleta realizada")
                else:
                    print(f"❌ {nome}: Falha na requisição")
            except Exception as e:
                print(f"❌ Erro ao coletar {nome}: {e}")
        
        # Consolidar dados atualizados
        programacao_atendimentos_cache = _consolidar_programacao_atendimentos()
        
        return jsonify({'status': 'success', 'message': 'Programação atualizada!'})
        
    except Exception as e:
        print(f"❌ Erro ao atualizar programação: {e}")
        return jsonify({'status': 'error', 'message': f'Erro na atualização: {str(e)}'})

# Inicialização
with app.app_context():
    programacao_atendimentos_cache = _consolidar_programacao_atendimentos()

# INICIAR AGENDAMENTO AUTOMÁTICO AO RODAR O APP
@app.before_first_request
def iniciar_agendamento():
    iniciar_agendamento_automatico()

if __name__ == '__main__':
    app.run(debug=os.getenv('FLASK_DEBUG', 'False').lower() == 'true', 
            host='0.0.0.0', port=5000)