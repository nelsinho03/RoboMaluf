# robo_santosbrasil.py - VERSÃO CORRIGIDA
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from datetime import datetime, timedelta
import time

class RoboSantosBrasil:

    def __init__(self):
        self.driver = None

    def iniciar_navegador(self):
        """Inicia o navegador Chrome em modo headless"""
        chrome_options = Options()
        chrome_options.add_argument("--headless")
        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--window-size=1920,1080")
        chrome_options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option('useAutomationExtension', False)
        
        try:
            self.driver = webdriver.Chrome(options=chrome_options)
            self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            print("✅ Navegador iniciado para Santos Brasil")
        except Exception as e:
            print(f"❌ Erro ao iniciar navegador para Santos Brasil: {e}")
            raise

    def acessar_pagina_santosbrasil(self):
        """Acessa a página da Santos Brasil contornando todos os obstáculos"""
        try:
            print("🌐 Acessando página da Santos Brasil...")
            self.driver.get("https://www.santosbrasil.com.br/v2021/lista-de-atracacao")
            print("✅ Página carregada")
            
            # AGUARDAR E LIDAR COM COOKIES (se houver)
            time.sleep(3)
            try:
                botoes_cookies = self.driver.find_elements(By.XPATH, "//button[contains(., 'Aceitar') or contains(., 'aceitar') or contains(., 'Accept')]")
                if botoes_cookies:
                    botoes_cookies[0].click()
                    print("✅ Cookies aceitos")
                    time.sleep(1)
            except:
                print("ℹ️  Nenhum popup de cookies encontrado")
            
            # CALCULAR DATAS
            data_atual = datetime.now()
            data_inicial = data_atual - timedelta(days=7)
            data_final = data_atual + timedelta(days=30)
            
            print(f"📅 Configurando datas: {data_inicial.strftime('%d/%m/%Y')} a {data_final.strftime('%d/%m/%Y')}")
            
            # AGUARDAR O FORMULÁRIO CARREGAR
            for tentativa in range(3):
                try:
                    WebDriverWait(self.driver, 10).until(
                        EC.presence_of_element_located((By.ID, "dataInicial"))
                    )
                    print("✅ Formulário encontrado")
                    break
                except:
                    print(f"⚠️  Tentativa {tentativa + 1}: Formulário não encontrado, recarregando...")
                    self.driver.refresh()
                    time.sleep(3)
            else:
                raise Exception("Formulário não carregado após 3 tentativas")
            
            # PREENCHER DATAS VIA JAVASCRIPT
            script = f"""
            document.getElementById('dataInicial').value = '{data_inicial.strftime("%Y-%m-%d")}';
            document.getElementById('dataFinal').value = '{data_final.strftime("%Y-%m-%d")}';
            
            ['change', 'input', 'blur'].forEach(evento => {{
                document.getElementById('dataInicial').dispatchEvent(new Event(evento, {{bubbles: true}}));
                document.getElementById('dataFinal').dispatchEvent(new Event(evento, {{bubbles: true}}));
            }});
            
            let botoes = document.querySelectorAll('button, input[type="submit"]');
            for (let botao of botoes) {{
                if (botao.textContent && botao.textContent.match(/buscar|filtrar|pesquisar|consultar/i)) {{
                    botao.click();
                    return true;
                }}
            }}
            
            let forms = document.querySelectorAll('form');
            if (forms.length > 0) {{
                forms[0].submit();
                return true;
            }}
            
            return false;
            """
            
            resultado = self.driver.execute_script(script)
            print(f"✅ JavaScript executado: {resultado}")
            
            # AGUARDAR CARREGAMENTO
            print("⏳ Aguardando carregamento...")
            time.sleep(5)
            
            if "lista-de-atracacao" not in self.driver.current_url:
                print("⚠️  Possível redirecionamento, voltando para a página de atracação...")
                self.driver.get("https://www.santosbrasil.com.br/v2021/lista-de-atracacao")
                time.sleep(3)
            
            try:
                WebDriverWait(self.driver, 15).until(
                    EC.presence_of_element_located((By.TAG_NAME, "table"))
                )
                print("✅ Tabela encontrada na página")
            except:
                print("⚠️  Tabela não encontrada, mas continuando com a extração...")
            
            return True
            
        except Exception as e:
            print(f"❌ Erro crítico: {e}")
            try:
                self.driver.save_screenshot("erro_final.png")
                with open("erro_final.html", "w", encoding="utf-8") as f:
                    f.write(self.driver.page_source)
                print("💾 Screenshot e HTML salvos para debug")
            except:
                pass
            return False

    def extrair_dados_santosbrasil_js(self):
        """Extrai dados com detecção INTELIGENTE de status baseado nos horários"""
        try:
            print("🔍 Extraindo dados com detecção inteligente de status...")
            
            script = """
            const dados = [];
            const linhas = document.querySelectorAll('#tableListaDeAtracacao tbody tr#tableRow');
            
            for (let linha of linhas) {
                const cells = linha.querySelectorAll('td');
                if (cells.length >= 10) {
                    // Extrair apenas o nome do navio
                    const nomeNavioElement = cells[2].querySelector('.p-preto');
                    const nomeNavio = nomeNavioElement ? nomeNavioElement.textContent.trim() : cells[2].textContent.trim();
                    
                    const registro = {
                        numero_viagem_site: cells[0]?.textContent?.trim() || '',
                        berco: cells[1]?.textContent?.trim() || '',
                        nome_navio: nomeNavio,
                        etb: cells[6]?.textContent?.trim() || '',
                        atb: cells[7]?.textContent?.trim() || '',
                        ets: cells[8]?.textContent?.trim() || '', 
                        ats: cells[9]?.textContent?.trim() || '',
                        status: 'Não identificado',
                        classe_cor: 'white'
                    };
                    
                    // 🔥 DETECÇÃO INTELIGENTE BASEADA NOS HORÁRIOS (MAIS CONFIÁVEL)
                    const atbPreenchido = registro.atb && registro.atb !== '--' && registro.atb !== '';
                    const atsPreenchido = registro.ats && registro.ats !== '--' && registro.ats !== '';
                    
                    if (atsPreenchido) {
                        // Se tem ATS preenchido → NAVIO JÁ DESATRACOU
                        registro.status = 'Desatracado';
                        registro.classe_cor = 'blue';
                    } else if (atbPreenchido) {
                        // Se tem ATB preenchido → NAVIO AINDA ATRACADO
                        registro.status = 'Atracado';
                        registro.classe_cor = 'gray';
                    } else {
                        // Se não tem horários reais, usa detecção por cor/class como fallback
                        const classes = linha.className.toLowerCase();
                        const estilo = window.getComputedStyle(linha);
                        const bgColor = estilo.backgroundColor;
                        
                        if (classes.includes('esperado') || bgColor.includes('216, 228, 188') || bgColor.includes('198, 224, 180')) {
                            registro.status = 'Esperado';
                            registro.classe_cor = 'green';
                        } else if (classes.includes('barra') || bgColor.includes('255, 255, 0') || bgColor.includes('255, 255, 153')) {
                            registro.status = 'Na Barra';
                            registro.classe_cor = 'yellow';
                        } else if (classes.includes('desatracado') || bgColor.includes('182, 210, 247') || bgColor.includes('173, 216, 230')) {
                            registro.status = 'Desatracado';
                            registro.classe_cor = 'blue';
                        } else {
                            // Default
                            registro.status = 'Atracado';
                            registro.classe_cor = 'gray';
                        }
                    }
                    
                    dados.push(registro);
                }
            }
            return dados;
            """
            
            dados = self.driver.execute_script(script)
            print(f"📊 Dados extraídos: {len(dados)} registros")
            
            # Debug: mostrar status detectados
            if dados:
                print("🔍 [DEBUG] Status detectados (baseado em horários):")
                for i, registro in enumerate(dados[:10]):
                    atb_status = "✅" if registro['atb'] and registro['atb'] != '--' else "❌"
                    ats_status = "✅" if registro['ats'] and registro['ats'] != '--' else "❌"
                    print(f"   {i+1}. {registro['nome_navio']} → ATB: {atb_status} ATS: {ats_status} → Status: {registro['status']}")
                    
            return dados
            
        except Exception as e:
            print(f"❌ Erro na extração: {e}")
            return []

    def executar_coleta(self):
        """Executa toda a coleta de dados da Santos Brasil"""
        try:
            self.iniciar_navegador()
            
            if self.acessar_pagina_santosbrasil():
                dados = self.extrair_dados_santosbrasil_js()
                return {
                    'timestamp': datetime.now().isoformat(),
                    'fonte': 'Santos Brasil',
                    'dados': dados
                }
            
            return None
            
        except Exception as e:
            print(f"💥 Erro durante execução da coleta da Santos Brasil: {e}")
            return None
            
        finally:
            self.fechar_navegador()

    def fechar_navegador(self):
        """Fecha o navegador"""
        if self.driver:
            self.driver.quit()
            print("🛑 Navegador da Santos Brasil fechado")

if __name__ == "__main__":
    robo = RoboSantosBrasil()
    resultado = robo.executar_coleta()
    if resultado:
        print(f"🎉 Coleta concluída com {len(resultado['dados'])} navios.")
    else:
        print("❌ Falha na coleta.")