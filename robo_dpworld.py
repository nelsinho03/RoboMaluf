# robo_dpworld.py - VERSÃO COM MAPEAMENTO CORRETO
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import time
import json
from datetime import datetime

class RoboDPWorld:
    def __init__(self):
        self.driver = None

    def iniciar_navegador(self):
        """Inicia o navegador em modo headless"""
        chrome_options = Options()
        chrome_options.add_argument("--headless")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--window-size=1920,1080")
        chrome_options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
        
        try:
            self.driver = webdriver.Chrome(options=chrome_options)
            print("✅ Navegador DP World iniciado")
            return True
        except Exception as e:
            print(f"❌ Erro ao iniciar navegador DP World: {e}")
            return False

    def executar_coleta(self):
        """Executa coleta completa com mapeamento correto"""
        try:
            if not self.iniciar_navegador():
                return None
            
            print("🚀 Iniciando coleta DP World...")
            self.driver.get("http://www.embraportonline.com.br/Navios/Escala")
            time.sleep(5)
            
            if "embraport" not in self.driver.current_url:
                print("❌ Página não carregou corretamente")
                return None
            
            # Coletar dados de cada filtro
            dados_previstos = self._coletar_filtro("Previstos")
            dados_operacao = self._coletar_filtro("Em Operação")
            dados_desatracados = self._coletar_filtro("Desatracados")
            
            # Consolidar todos os dados
            todos_dados = dados_previstos + dados_operacao + dados_desatracados
            
            # Remover duplicatas
            dados_unicos = self._remover_duplicatas(todos_dados)
            
            print(f"🎉 Coleta concluída: {len(dados_unicos)} navios únicos")
            
            return {
                'timestamp': datetime.now().isoformat(),
                'fonte': 'DP World',
                'dados': dados_unicos
            }
            
        except Exception as e:
            print(f"❌ Erro na coleta DP World: {e}")
            import traceback
            traceback.print_exc()
            return None
        finally:
            self.fechar_navegador()

    def _coletar_filtro(self, filtro):
        """Coleta dados de um filtro específico"""
        print(f"🔍 Coletando filtro: {filtro}")
        
        try:
            # Clicar no filtro
            xpath_botao = f"//label[contains(., '{filtro}')]"
            botao = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, xpath_botao))
            )
            self.driver.execute_script("arguments[0].click();", botao)
            time.sleep(3)
            
            return self._extrair_dados_mapeamento_correto(filtro)
            
        except Exception as e:
            print(f"⚠️ Erro no filtro {filtro}: {e}")
            return []

    def _extrair_dados_mapeamento_correto(self, filtro):
        """Extrai dados com MAPEAMENTO CORRETO baseado no seu exemplo"""
        dados = []
        
        try:
            tabelas = self.driver.find_elements(By.TAG_NAME, "table")
            
            for tabela in tabelas:
                html_tabela = tabela.get_attribute('innerHTML')
                if "NAVIO" in html_tabela and "VIAGEM" in html_tabela:
                    linhas = tabela.find_elements(By.TAG_NAME, "tr")[1:]  # Pular cabeçalho
                    
                    for linha in linhas:
                        try:
                            celulas = linha.find_elements(By.TAG_NAME, "td")
                            
                            # Ajuste o mínimo de células para 11, pois o botão de detalhes é a 12ª célula (índice 11)
                            # e a previsão de saída é a 11ª célula (índice 10)
                            if len(celulas) >= 11:  # Mínimo de células para ter a Previsão de Saída e o botão
                                navio = celulas[0].text.strip()
                                
                                if navio and navio not in ['Navio', '']:
                                    # 🎯 NOVO MAPEAMENTO CORRETO BASEADO NA SUA IMAGEM DO SITE E NO HTML FORNECIDO:
                                    # 0: Navio, 1: Viagem, 5: Berço, 6: ChegadaDATA (Previsão de Atracação), 7: ATADATA (Atracação),
                                    # 8: OperacaoInicioDATA, 9: OperacaoFimDATA, 10: ETDDATA (Previsão de Saída)
                                    
                                    # Definir a atracação com base no filtro
                                    atracacao_valor = ''
                                    if filtro == "Em Operação" or filtro == "Desatracados":
                                        # A coluna 7 (ATADATA) contém o horário de atracação real.
                                        atracacao_valor = celulas[7].text.strip() if len(celulas) > 7 else ''
                                    # Se o filtro for "Previstos", atracacao_valor permanece vazio.

                                    navio_data = {
                                        'nome_navio': navio,
                                        'numero_viagem': celulas[1].text.strip(),
                                        'berco': celulas[5].text.strip(),
                                        'chegada': celulas[6].text.strip(),  # <-- AGORA É celulas[6] para ChegadaDATA
                                        'atracacao': atracacao_valor,         # <-- Atracação condicional (celulas[7])
                                        'previsao_saida': celulas[10].text.strip(), # <-- CORRIGIDO PARA celulas[10] para ETDDATA
                                        'status': filtro
                                    }
                                    
                                    dados.append(navio_data)
                                    print(f"✅ {filtro}: {navio}")
                                    print(f"   🎯 Chegada: '{navio_data['chegada']}'")
                                    print(f"   🎯 Atracação: '{navio_data['atracacao']}'") 
                                    print(f"   🎯 Previsão Saída: '{navio_data['previsao_saida']}'")
                                    
                        except Exception as e:
                            print(f"❌ Erro ao processar célula na linha: {e}") # Adicionado para debug
                            continue
                    
                    break
                    
        except Exception as e:
            print(f"❌ Erro ao extrair dados: {e}")
            
        return dados

    def _remover_duplicatas(self, dados):
        """Remove duplicatas"""
        seen = set()
        unique = []
        for navio in dados:
            chave = f"{navio['nome_navio']}_{navio['numero_viagem']}"
            if chave not in seen:
                seen.add(chave)
                unique.append(navio)
        return unique

    def fechar_navegador(self):
        """Fecha o navegador"""
        if self.driver:
            self.driver.quit()
            print("🛑 Navegador DP World fechado")

def main():
    robo = RoboDPWorld()
    resultado = robo.executar_coleta()
    
    if resultado:
        with open('dados_dpworld_corrigido.json', 'w', encoding='utf-8') as f:
            json.dump(resultado, f, ensure_ascii=False, indent=2)
        print(f"💾 Dados salvos: {len(resultado['dados'])} navios")
        
        # Mostrar exemplo CORRETO
        if resultado['dados']:
            print("\n📝 EXEMPLO CORRETO (BASEADO NO SEU EXEMPLO):")
            for navio in resultado['dados'][:3]:
                print(f"🚢 {navio['nome_navio']} (Viagem: {navio['numero_viagem']})")
                print(f"   Berço: {navio['berco']}")
                print(f"   Chegada: '{navio['chegada']}'")  # → Previsão de Atracação
                print(f"   Atracação: '{navio['atracacao']}'")  # → Atracação  
                print(f"   Início Operação: '{navio['inicio_operacao']}'")
                print(f"   Previsão Saída: '{navio['previsao_saida']}'")  # → Previsão de Saída
                print(f"   Status: {navio['status']}")
                print()

if __name__ == "__main__":
    main()