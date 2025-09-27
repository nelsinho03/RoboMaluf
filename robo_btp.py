from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import time
import json
from datetime import datetime

class RoboBTP:

    def __init__(self):
        self.driver = None
        self.dados = []

    def iniciar_navegador(self):
        """Inicia o navegador Chrome em modo headless"""
        chrome_options = Options()
        chrome_options.add_argument("--headless")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("--window-size=1920,1080")
        chrome_options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
        
        try:
            service = Service(ChromeDriverManager().install())
            self.driver = webdriver.Chrome(service=service, options=chrome_options)
            print("✅ Navegador iniciado para BTP")
        except Exception as e:
            print(f"❌ Erro ao iniciar navegador: {e}")
            try:
                self.driver = webdriver.Chrome(options=chrome_options)
                print("✅ Navegador iniciado (método alternativo)")
            except Exception as e2:
                print(f"❌ Erro alternativo: {e2}")
                raise

    def acessar_pagina_btp(self):
        """Acessa a página do BTP e aguarda o carregamento"""
        try:
            print("🌐 Acessando página do BTP...")
            self.driver.get("https://portaldocliente.btp.com.br/sistemas/processos-logisticos/ConsultasLivres/listaatracacaoindex")
            
            # Aguarda o iframe carregar
            WebDriverWait(self.driver, 20).until(
                EC.presence_of_element_located((By.TAG_NAME, "iframe"))
            )
            
            # Muda para o contexto do iframe
            iframe = self.driver.find_element(By.TAG_NAME, "iframe")
            self.driver.switch_to.frame(iframe)
            
            print("✅ Iframe do BTP carregado")
            return True
            
        except Exception as e:
            print(f"❌ Erro ao acessar página do BTP: {e}")
            return False

    def aguardar_tabela_carregar(self, timeout=30): # O parâmetro 'timeout' pode ser ignorado ou alterado para 45
        """Aguarda a tabela de dados carregar completamente"""
        try:
            print("⏳ Aguardando tabela carregar...")
            # Aumente o tempo limite aqui
            WebDriverWait(self.driver, 45).until( # <--- MUDAR ESTA LINHA
                EC.presence_of_element_located((By.CLASS_NAME, "jtable-data-row"))
            )
            
            # Aguarda mais um pouco para garantir que todos os dados estejam carregados
            time.sleep(5)
            print("✅ Tabela carregada com sucesso")
            return True
            
        except Exception as e:
            print(f"❌ Erro ao aguardar tabela: {e}")
            return False

    def extrair_dados_btp(self):
        """Extrai todos os dados da tabela do BTP"""
        try:
            print("🔍 Extraindo dados do BTP...")
            
            linhas = self.driver.find_elements(By.CLASS_NAME, "jtable-data-row")
            print(f"📊 Encontradas {len(linhas)} linhas na tabela")
            
            dados_extraidos = []
            
            for linha in linhas:
                try:
                    celulas = linha.find_elements(By.TAG_NAME, "td")
                    
                    if len(celulas) >= 10:
                        navio = {
                            'nome_navio': celulas[1].text.strip(),
                            'numero_viagem': celulas[2].text.strip(),
                            'dt_prev_atrac': celulas[6].text.strip(),
                            'dt_atracacao': celulas[7].text.strip(),
                            'dt_prev_saida': celulas[8].text.strip(),
                            'dt_saida': celulas[9].text.strip(),
                            'status': self._extrair_status(linha.get_attribute("class"))
                        }
                        
                        dados_extraidos.append(navio)
                        print(f"✅ Extraído: {navio['nome_navio']}")
                        
                except Exception as e:
                    print(f"❌ Erro ao processar linha: {e}")
                    continue
            
            print(f"📊 Dados extraídos: {len(dados_extraidos)} navios")
            return dados_extraidos
            
        except Exception as e:
            print(f"❌ Erro ao extrair dados do BTP: {e}")
            return []

    def _extrair_status(self, classes):
        """Extrai o status das classes CSS e formata corretamente"""
        classes_list = classes.split()
        
        if 'atracado' in classes_list:
            return 'Atracado'  # ⬅️ Primeira letra maiúscula
        elif 'desatracado' in classes_list:
            return 'Desatracado'  # ⬅️ Primeira letra maiúscula
        elif 'naBarra' in classes_list:
            return 'Na Barra'  # ⬅️ Agora com espaço e capitalizado
        elif 'esperados' in classes_list:
            return 'Previstos'  # ⬅️ Nome mais apropriado
        return 'Outro'  # ⬅️ Primeira letra maiúscula

    def executar_coleta(self):
        """Executa toda a coleta de dados do BTP"""
        try:
            self.iniciar_navegador()
            
            if self.acessar_pagina_btp():
                if self.aguardar_tabela_carregar():
                    dados = self.extrair_dados_btp()
                    return {
                        'timestamp': datetime.now().isoformat(),
                        'fonte': 'BTP',
                        'dados': dados
                    }
            
            return None
            
        except Exception as e:
            print(f"💥 Erro durante execução: {e}")
            return None
            
        finally:
            self.fechar_navegador()

    def fechar_navegador(self):
        """Fecha o navegador"""
        if self.driver:
            self.driver.quit()
            print("🛑 Navegador fechado")

# Função principal para teste
def main():
    robo = RoboBTP()
    dados = robo.executar_coleta()
    
    if dados:
        print(f"🎉 Coleta BTP concluída: {len(dados['dados'])} navios")
        with open('dados_btp.json', 'w', encoding='utf-8') as f:
            json.dump(dados, f, ensure_ascii=False, indent=2)
        print("💾 Dados salvos em dados_btp.json")
    else:
        print("❌ Falha na coleta do BTP")

if __name__ == "__main__":
    main()