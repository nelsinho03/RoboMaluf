# database.py - VERSÃO OTIMIZADA
import sqlite3
import json
from datetime import datetime
from functools import lru_cache
from pathlib import Path

class Database:
    def __init__(self, db_name="monitoramento_navios.db"):
        self.db_name = db_name
        self._criar_tabelas()
        self._verificar_e_atualizar_schema()

    def _criar_tabelas(self):
        """Cria tabelas necessárias"""
        tabelas = [
            """CREATE TABLE IF NOT EXISTS navios_monitorados (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                imo TEXT UNIQUE, nome_navio TEXT, numero_viagem TEXT,
                terminal_interesse TEXT, local_atracacao_manual TEXT,
                etb_manual TEXT, ets_manual TEXT, atendimento_realizado TEXT DEFAULT 'Não',
                ativo BOOLEAN DEFAULT 1, data_cadastro TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )""",
            """CREATE TABLE IF NOT EXISTS dados_coletados (
                id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp_coleta TIMESTAMP,
                fonte TEXT, tipo_dado TEXT, imo TEXT, nome_navio TEXT, dados_json TEXT,
                processado BOOLEAN DEFAULT 0, FOREIGN KEY (imo) REFERENCES navios_monitorados (imo)
            )"""
        ]
        
        with sqlite3.connect(self.db_name) as conn:
            cursor = conn.cursor()
            for tabela in tabelas:
                cursor.execute(tabela)
            conn.commit()

    def _verificar_e_atualizar_schema(self):
        """Verifica e atualiza schema do banco"""
        colunas_necessarias = [
            'numero_viagem', 'local_atracacao_manual', 'etb_manual', 
            'ets_manual', 'atendimento_realizado'
        ]
        
        with sqlite3.connect(self.db_name) as conn:
            cursor = conn.cursor()
            cursor.execute("PRAGMA table_info(navios_monitorados)")
            colunas_existentes = [col[1] for col in cursor.fetchall()]
            
            for coluna in colunas_necessarias:
                if coluna not in colunas_existentes:
                    tipo = "TEXT DEFAULT 'Não'" if coluna == 'atendimento_realizado' else "TEXT"
                    cursor.execute(f"ALTER TABLE navios_monitorados ADD COLUMN {coluna} {tipo}")
                    print(f"✅ Coluna '{coluna}' adicionada")
            
            conn.commit()

    # Operações básicas com tratamento de erro
    def _executar_query(self, query, params=(), commit=True):
        """Executa query com tratamento de erro padrão"""
        try:
            with sqlite3.connect(self.db_name) as conn:
                cursor = conn.cursor()
                cursor.execute(query, params)
                if commit:
                    conn.commit()
                return cursor
        except sqlite3.Error as e:
            print(f"❌ Erro de banco: {e}")
            return None

    def adicionar_navio(self, imo, nome_navio, numero_viagem=None, terminal_interesse=None, 
                       local_atracacao_manual=None, etb_manual=None, ets_manual=None, 
                       atendimento_realizado='Não'):
        """Adiciona navio para monitoramento"""
        query = """INSERT OR REPLACE INTO navios_monitorados 
                  (imo, nome_navio, numero_viagem, terminal_interesse, 
                   local_atracacao_manual, etb_manual, ets_manual, atendimento_realizado) 
                  VALUES (?, ?, ?, ?, ?, ?, ?, ?)"""
        
        cursor = self._executar_query(query, (
            imo, nome_navio, numero_viagem, terminal_interesse,
            local_atracacao_manual, etb_manual, ets_manual, atendimento_realizado
        ))
        
        if cursor:
            self.invalidar_cache_navios()
            print(f"✅ Navio {nome_navio} adicionado!")
            return True
        return False

    def remover_navio(self, imo):
        """Remove navio do monitoramento"""
        cursor = self._executar_query("DELETE FROM navios_monitorados WHERE imo = ?", (imo,))
        success = cursor and cursor.rowcount > 0
        if success:
            self.invalidar_cache_navios()
        return success

    @lru_cache(maxsize=100)
    def obter_navios_monitorados_cached(self):
        return self.obter_navios_monitorados()

    def obter_navios_monitorados(self):
        """Retorna todos os navios monitorados"""
        cursor = self._executar_query(
            "SELECT imo, nome_navio, numero_viagem, terminal_interesse, "
            "local_atracacao_manual, etb_manual, ets_manual, atendimento_realizado "
            "FROM navios_monitorados WHERE ativo = 1", 
            commit=False
        )
        return cursor.fetchall() if cursor else []

    def invalidar_cache_navios(self):
        """Invalida cache de navios"""
        self.obter_navios_monitorados_cached.cache_clear()

    def limpar_dados_navios_monitorados(self):
        """Remove dados dos navios monitorados"""
        navios = self.obter_navios_monitorados_cached()
        if not navios:
            return True
            
        imos_monitorados = [navio[0] for navio in navios]
        placeholders = ','.join('?' * len(imos_monitorados))
        
        cursor = self._executar_query(
            f"DELETE FROM dados_coletados WHERE imo IN ({placeholders})", 
            imos_monitorados
        )
        return cursor is not None

    def salvar_dados_coleta(self, dados_coleta):
        """Salva dados de coleta - apenas navios monitorados"""
        registros_inseridos = 0
        timestamp = dados_coleta['timestamp']
        imos_monitorados = [navio[0] for navio in self.obter_navios_monitorados_cached()]

        tipos_dados = [
            ('movimentos', 'movimento'), ('manobras', 'manobra'),
            ('atracados', 'atracado'), ('fundeados', 'fundeado')
        ]

        with sqlite3.connect(self.db_name) as conn:
            cursor = conn.cursor()
            
            for chave, tipo in tipos_dados:
                for item in dados_coleta.get(chave, []):
                    imo = item.get('imo', '')
                    if imo and imo != 'N/A' and imo in imos_monitorados:
                        cursor.execute(
                            "INSERT INTO dados_coletados (timestamp_coleta, fonte, tipo_dado, imo, nome_navio, dados_json) VALUES (?, ?, ?, ?, ?, ?)",
                            (timestamp, 'Praticagem', tipo, imo, item.get('navio', ''), json.dumps(item))
                        )
                        registros_inseridos += 1
            
            conn.commit()
        
        print(f"💾 Dados salvos: {registros_inseridos} registros")
        return registros_inseridos

    def obter_dados_navios_monitorados(self, limite=100):
        """Retorna dados dos navios monitorados"""
        cursor = self._executar_query('''
            SELECT dc.timestamp_coleta, dc.tipo_dado, dc.dados_json, 
                   nm.nome_navio, nm.terminal_interesse
            FROM dados_coletados dc
            INNER JOIN navios_monitorados nm ON dc.imo = nm.imo
            WHERE nm.ativo = 1
            ORDER BY dc.timestamp_coleta DESC 
            LIMIT ?
        ''', (limite,), commit=False)
        
        return cursor.fetchall() if cursor else []

    def atualizar_navio_manual(self, imo, local_atracacao_manual, etb_manual, ets_manual):
        """Atualiza campos manuais do navio"""
        cursor = self._executar_query('''
            UPDATE navios_monitorados 
            SET local_atracacao_manual = ?, etb_manual = ?, ets_manual = ?
            WHERE imo = ?
        ''', (local_atracacao_manual, etb_manual, ets_manual, imo))
        
        if cursor:
            self.invalidar_cache_navios()
        return cursor is not None

    def atualizar_atendimento_navio(self, imo, atendimento_realizado):
        """Atualiza status de atendimento"""
        cursor = self._executar_query('''
            UPDATE navios_monitorados 
            SET atendimento_realizado = ?
            WHERE imo = ?
        ''', (atendimento_realizado, imo))
        
        if cursor:
            self.invalidar_cache_navios()
        return cursor is not None

# Teste simplificado
if __name__ == "__main__":
    db = Database()
    print("✅ Banco de dados otimizado inicializado!")