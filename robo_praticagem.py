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
import platform
import os
import re

class RoboPraticagem:

    def __init__(self):
        self.driver = None
        self.navios_monitorados = []  # Lista de IMOs monitorados

    def carregar_navios_monitorados(self, imos):
        """Carrega a lista de IMOs que devem ser monitorados"""
        self.navios_monitorados = imos
        print(f"📋 IMOs carregados para filtro: {imos}")

    def iniciar_navegador(self):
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
            print("✅ Navegador iniciado")
        except Exception as e:
            print(f"❌ Erro ao iniciar navegador: {e}")
            try:
                self.driver = webdriver.Chrome(options=chrome_options)
                print("✅ Navegador iniciado (método alternativo)")
            except Exception as e2:
                print(f"❌ Erro alternativo: {e2}")
                raise

    def _converter_rgb_para_hex(self, rgb_str):
        """Converte formato RGB para hexadecimal"""
        try:
            # Extrai números do RGB
            numbers = re.findall(r'\d+', rgb_str)
            if len(numbers) >= 3:
                r, g, b = map(int, numbers[:3])
                return f"#{r:02x}{g:02x}{b:02x}"
            return rgb_str
        except:
            return rgb_str

    def _extrair_cor_linha(self, linha):
        """Extrai a cor de fundo da linha de forma mais robusta"""
        try:
            # 1. Primeiro tenta pelo style inline
            style = linha.get_attribute("style") or ""
            if "background:" in style.lower():
                partes = style.lower().split("background:")[1].split(";")
                cor = partes[0].strip()
                # Limpa possíveis espaços e aspas
                cor = cor.replace("'", "").replace('"', '').strip()
                if cor and cor != "":
                    if 'rgb' in cor.lower():
                        cor = self._converter_rgb_para_hex(cor)
                    return cor
            
            # 2. Tenta pela propriedade CSS background-color
            try:
                bg_color = linha.value_of_css_property("background-color")
                if bg_color and bg_color != "rgba(0, 0, 0, 0)":  # Cor transparente
                    if 'rgb' in bg_color.lower():
                        bg_color = self._converter_rgb_para_hex(bg_color)
                    return bg_color
            except:
                pass
            
            # 3. Tenta pela classe CSS
            classe = linha.get_attribute("class") or ""
            if classe:
                # Mapeamento de classes comuns para cores
                classe_cores = {
                    "bg-danger": "#ff4a4a",
                    "bg-primary": "#007bff", 
                    "bg-warning": "#ffff00",
                    "bg-info": "#00bfff",
                    "bg-light": "#ffffff",
                    "bg-success": "#28a745",
                    "bg-secondary": "#6c757d"
                }
                for cls, cor in classe_cores.items():
                    if cls in classe:
                        return cor
            
            return None
            
        except Exception as e:
            print(f"❌ Erro ao extrair cor: {e}")
            return None

    def fazer_login(self, usuario, senha):
        try:
            print("🌐 Acessando página de login...")
            self.driver.get("https://login.sppilots.com.br/santos")
            usuario_input = WebDriverWait(self.driver, 15).until(
                EC.presence_of_element_located((By.NAME, "usuario"))
            )
            senha_input = self.driver.find_element(By.NAME, "senha")
            usuario_input.clear()
            senha_input.clear()
            usuario_input.send_keys(usuario)
            senha_input.send_keys(senha)
            login_button = self.driver.find_element(By.XPATH, "//button[@type='submit']")
            login_button.click()
            time.sleep(8)
            if "servicos" not in self.driver.current_url:
                self.driver.get("https://login.sppilots.com.br/servicos")
                time.sleep(5)
            try:
                WebDriverWait(self.driver, 15).until(
                    EC.presence_of_element_located((By.XPATH, "//*[contains(text(), 'Serviços de Praticagem')]"))
                )
                print("✅ Login realizado com sucesso!")
                return True
            except:
                print("❌ Falha no login - elemento não encontrado")
                try:
                    error_msg = self.driver.find_element(By.CLASS_NAME, "alert-danger")
                    print(f"❌ Mensagem de erro: {error_msg.text}")
                except:
                    print("❌ Não foi possível identificar o erro de login")
                return False
        except Exception as e:
            print(f"❌ Erro durante login: {e}")
            return False

    def _extrair_movimentos(self):
        try:
            dados = []
            movimentos_section = self.driver.find_element(By.ID, "movimentos")
            tabela = movimentos_section.find_element(By.TAG_NAME, "table")
            linhas = tabela.find_elements(By.TAG_NAME, "tr")[1:]  # Pula o cabeçalho

            legenda_cores = {
                "#ff4a4a": "Manobra Encerrada",
                "#00bfff": "Manobra em Andamento",
                "#b7b7ff": "Manobra confirmada pela Praticagem",
                "#ffff00": "Manobra confirmada pelo Agente",
                "#ffffff": "Manobra em Previsão",
            }

            for linha in linhas:
                try:
                    cor = self._extrair_cor_linha(linha)
                    celulas = linha.find_elements(By.TAG_NAME, "td")
                    
                    # ESTRUTURA CORRIGIDA - baseada na quantidade de colunas
                    if len(celulas) >= 9:  # Agora temos 9 colunas
                        movimento = {
                            'imo': celulas[0].text.strip(),
                            'navio': celulas[1].text.strip(),
                            'mv': celulas[2].text.strip(),
                            'loc1': celulas[3].text.strip(),
                            'loc2': celulas[4].text.strip(),
                            'pob': celulas[5].text.strip(),
                            'passag': celulas[6].text.strip(),  # COLUNA PASSAG CORRIGIDA
                            'calado': celulas[7].text.strip(),
                            'agente': celulas[8].text.strip(),
                            'status_cor': cor,
                            'status': legenda_cores.get(cor, "Desconhecido")
                        }
                        
                        # FILTRAR APENAS NAVIOS MONITORADOS
                        if movimento['imo'] and movimento['navio'] and movimento['imo'] != 'N/A':
                            if not self.navios_monitorados or movimento['imo'] in self.navios_monitorados:
                                dados.append(movimento)
                                print(f"✅ Movimento para IMO {movimento['imo']} ({movimento['navio']}) - Status: {movimento['status']}")
                            else:
                                print(f"⏭️ IMO {movimento['imo']} não está na lista de monitorados (movimento)")
                    else:
                        print(f"⚠️  Linha com número inválido de colunas: {len(celulas)}")
                        
                except Exception as e:
                    print(f"❌ Erro ao processar linha de movimento: {e}")
                    continue

            print(f"📊 Movimentos extraídos: {len(dados)}")
            return dados

        except Exception as e:
            print(f"❌ Erro ao extrair movimentos: {e}")
            import traceback
            traceback.print_exc()
            return []

    def _extrair_manobras(self):
        try:
            dados = []
            manobras_section = self.driver.find_element(By.ID, "manobras")
            tabela = manobras_section.find_element(By.TAG_NAME, "table")
            linhas = tabela.find_elements(By.TAG_NAME, "tr")[1:]

            legenda_cores = {
                "#ff4a4a": "Manobra Encerrada",
                "#00bfff": "Manobra em Andamento",
                "#b7b7ff": "Manobra confirmada pela Praticagem",
                "#ffff00": "Manobra confirmada pelo Agente",
                "#ffffff": "Manobra em Previsão",
            }

            for linha in linhas:
                try:
                    cor = self._extrair_cor_linha(linha)
                    celulas = linha.find_elements(By.TAG_NAME, "td")
                    if len(celulas) >= 6:
                        manobra = {
                            'imo': celulas[0].text.strip(),
                            'navio': celulas[1].text.strip(),
                            'mv': celulas[2].text.strip(),
                            'loc1': celulas[3].text.strip(),
                            'loc2': celulas[4].text.strip(),
                            'agente': celulas[5].text.strip(),
                            'status_cor': cor,
                            'status': legenda_cores.get(cor, "Desconhecido")
                        }
                        
                        # FILTRAR APENAS NAVIOS MONITORADOS
                        if manobra['imo'] and manobra['navio'] and manobra['imo'] != 'N/A':
                            if not self.navios_monitorados or manobra['imo'] in self.navios_monitorados:
                                dados.append(manobra)
                                print(f"✅ Manobra para IMO {manobra['imo']} ({manobra['navio']}) - Status: {manobra['status']}")
                            else:
                                print(f"⏭️ IMO {manobra['imo']} não está na lista de monitorados (manobra)")
                except Exception as e:
                    print(f"❌ Erro ao processar linha de manobra: {e}")
                    continue

            print(f"📊 Manobras extraídas: {len(dados)}")
            return dados

        except Exception as e:
            print(f"❌ Erro ao extrair manobras: {e}")
            return []

    def _extrair_atracados(self):
        try:
            dados = []
            atracados_section = self.driver.find_element(By.ID, "atracados")
            tabela = atracados_section.find_element(By.TAG_NAME, "table")
            linhas = tabela.find_elements(By.TAG_NAME, "tr")[1:]
            for linha in linhas:
                try:
                    celulas = linha.find_elements(By.TAG_NAME, "td")
                    if len(celulas) >= 3:
                        atracado = {
                            'imo': celulas[0].text.strip(),
                            'navio': celulas[1].text.strip(),
                            'local': celulas[2].text.strip()
                        }
                        
                        # FILTRAR APENAS NAVIOS MONITORADOS
                        if atracado['imo'] and atracado['navio'] and atracado['imo'] != 'N/A':
                            if not self.navios_monitorados or atracado['imo'] in self.navios_monitorados:
                                dados.append(atracado)
                                print(f"✅ Atracado para IMO {atracado['imo']} ({atracado['navio']})")
                            else:
                                print(f"⏭️ IMO {atracado['imo']} não está na lista de monitorados (atracado)")
                except Exception as e:
                    print(f"❌ Erro ao processar linha de atracado: {e}")
                    continue
            print(f"📊 Atracados extraídos: {len(dados)}")
            return dados
        except Exception as e:
            print(f"❌ Erro ao extrair atracados: {e}")
            return []

    def _extrair_fundeados(self):
        try:
            dados = []
            fundeados_section = self.driver.find_element(By.ID, "fundeados")
            tabela = fundeados_section.find_element(By.TAG_NAME, "table")
            linhas = tabela.find_elements(By.TAG_NAME, "tr")[1:]
            for linha in linhas:
                try:
                    celulas = linha.find_elements(By.TAG_NAME, "td")
                    if len(celulas) >= 3:
                        fundeado = {
                            'imo': celulas[0].text.strip(),
                            'navio': celulas[1].text.strip(),
                            'fundeio': celulas[2].text.strip()
                        }
                        
                        # FILTRAR APENAS NAVIOS MONITORADOS
                        if fundeado['imo'] and fundeado['navio'] and fundeado['imo'] != 'N/A':
                            if not self.navios_monitorados or fundeado['imo'] in self.navios_monitorados:
                                dados.append(fundeado)
                                print(f"✅ Fundeado para IMO {fundeado['imo']} ({fundeado['navio']})")
                            else:
                                print(f"⏭️ IMO {fundeado['imo']} não está na lista de monitorados (fundeado)")
                except Exception as e:
                    print(f"❌ Erro ao processar linha de fundeado: {e}")
                    continue
            print(f"📊 Fundeados extraídos: {len(dados)}")
            return dados
        except Exception as e:
            print(f"❌ Erro ao extrair fundeados: {e}")
            return []

    def extrair_dados_tabelas(self):
        try:
            print("🔍 Extraindo dados das tabelas...")
            time.sleep(5)
            
            # Debug: salvar HTML para análise
            try:
                import tempfile
                page_source = self.driver.page_source
                
                # salva em diretório temporário (sempre permitido)
                debug_path = os.path.join(tempfile.gettempdir(), "debug_page.html")
                
                with open(debug_path, "w", encoding="utf-8") as f:
                    f.write(page_source)
                print(f"💾 HTML salvo em {debug_path}")
            except Exception as e:
                print(f"❌ Não foi possível salvar HTML para debug: {e}")

            dados = {
                'movimentos': self._extrair_movimentos(),
                'manobras': self._extrair_manobras(),
                'atracados': self._extrair_atracados(),
                'fundeados': self._extrair_fundeados(),
                'timestamp': datetime.now().isoformat()
            }
            
            print(f"✅ Dados extraídos: {len(dados['movimentos'])} movimentos, "
                  f"{len(dados['manobras'])} manobras, "
                  f"{len(dados['atracados'])} atracados, "
                  f"{len(dados['fundeados'])} fundeados")
            return dados
            
        except Exception as e:
            print(f"❌ Erro ao extrair dados: {e}")
            import traceback
            traceback.print_exc()
            return None

    def salvar_dados(self, dados, arquivo="dados_praticagem.json"):
        try:
            with open(arquivo, 'w', encoding='utf-8') as f:
                json.dump(dados, f, ensure_ascii=False, indent=2)
            print(f"💾 Dados salvos em {arquivo}")
        except Exception as e:
            print(f"❌ Erro ao salvar dados: {e}")

    def fechar_navegador(self):
        if self.driver:
            self.driver.quit()
            print("🛑 Navegador fechado")

def main():
    USUARIO = os.getenv('PRATICAGEM_USUARIO')
    SENHA = os.getenv('PRATICAGEM_SENHA')
    robo = RoboPraticagem()
    try:
        robo.iniciar_navegador()
        if robo.fazer_login(USUARIO, SENHA):
            dados = robo.extrair_dados_tabelas()
            if dados:
                robo.salvar_dados(dados)
                print("🎉 Coleta concluída com sucesso!")
            else:
                print("❌ Falha na coleta de dados")
        else:
            print("❌ Falha no login")
    except Exception as e:
        print(f"💥 Erro durante execução: {e}")
        import traceback
        traceback.print_exc()
    finally:
        robo.fechar_navegador()

if __name__ == "__main__":
    main()