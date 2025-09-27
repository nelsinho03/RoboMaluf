import schedule
import time
import requests
import threading
from datetime import datetime
import logging

# Configurar logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

class AgendadorColeta:
    def __init__(self, base_url="http://127.0.0.1:5000"):
        self.base_url = base_url
        self.rodando = False
        
    def executar_coleta_completa(self):
        """Executa coleta completa de todos os terminais"""
        try:
            logging.info("🔄 INICIANDO COLETA AUTOMÁTICA PROGRAMADA")
            
            # Coletar dados da praticagem
            response_praticagem = requests.post(f"{self.base_url}/api/coletar-manual")
            if response_praticagem.status_code == 200:
                logging.info("✅ Praticagem coletada com sucesso")
            else:
                logging.error("❌ Falha na coleta da praticagem")
            
            # Coletar dados dos terminais
            terminais = ['btp', 'santosbrasil', 'dpworld']
            for terminal in terminais:
                try:
                    response = requests.post(f"{self.base_url}/api/coletar-{terminal}")
                    if response.status_code == 200:
                        logging.info(f"✅ {terminal.upper()} coletado com sucesso")
                    else:
                        logging.error(f"❌ Falha na coleta do {terminal}")
                    time.sleep(2)  # Pequena pausa entre coletas
                except Exception as e:
                    logging.error(f"❌ Erro ao coletar {terminal}: {e}")
            
            logging.info("🎉 COLETA AUTOMÁTICA CONCLUÍDA")
            
        except Exception as e:
            logging.error(f"💥 Erro crítico na coleta automática: {e}")

    def iniciar_agendamento(self):
        """Inicia o agendamento das coletas automáticas"""
        if self.rodando:
            logging.warning("⚠️ Agendador já está rodando")
            return
            
        self.rodando = True
        
        # Agendar coletas a cada 30 minutos
        schedule.every(30).minutes.do(self.executar_coleta_completa)
        
        # Coleta imediata ao iniciar (com delay para app subir)
        schedule.every(1).minutes.do(self.executar_coleta_completa).run_once()
        
        # Agendar também em horários específicos (7h, 12h, 18h)
        schedule.every().day.at("07:00").do(self.executar_coleta_completa)
        schedule.every().day.at("12:00").do(self.executar_coleta_completa)
        schedule.every().day.at("18:00").do(self.executar_coleta_completa)
        
        logging.info("⏰ Agendador iniciado - Coletas a cada 30 minutos")
        
        # Loop de execução em thread separada
        def rodar_agendador():
            while self.rodando:
                schedule.run_pending()
                time.sleep(1)
        
        thread = threading.Thread(target=rodar_agendador, daemon=True)
        thread.start()

    def parar_agendamento(self):
        """Para o agendamento"""
        self.rodando = False
        schedule.clear()
        logging.info("🛑 Agendador parado")

# Instância global
agendador = AgendadorColeta()

def iniciar_agendamento_automatico():
    """Função para iniciar o agendamento automaticamente"""
    agendador.iniciar_agendamento()

if __name__ == "__main__":
    # Para teste direto
    agendador.iniciar_agendamento()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        agendador.parar_agendamento()