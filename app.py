from flask import Flask, render_template, request, redirect, url_for, jsonify
from flask_socketio import SocketIO, emit, join_room
import uuid
import traceback  # Biar error detailnya keliatan di console

app = Flask(__name__)
app.config['SECRET_KEY'] = 'kunci_rahasia_2026_ubah_sesuka_hati'
socketio = SocketIO(app, cors_allowed_origins="*", logger=True, engineio_logger=True)

# ========== DATABASE MEMORI ==========
# Struktur: { 'id_ruang_voting': {'pertanyaan':'...', 'pilihan':['A','B'], 'suara':[0,0]} }
kumpulan_polling = {}

# Buat nyimpen siapa aja yang udah vote (berdasarkan IP + ID Polling)
# Biar 1 IP ga bisa vote berkali-kali di polling yang sama
daftar_blacklist_vote = {}

# ========== FUNGSI BANTU ==========
def ambil_ip_client():
    """Coba ambil IP client, kalo ga dapet kasih default aja"""
    try:
        # Kalo pake reverse proxy, ambil dari header
        return request.remote_addr or '127.0.0.1'
    except:
        return '0.0.0.0'

# ========== ROUTE HTTP (REST) ==========
@app.route('/')
def halaman_utama():
    try:
        return render_template('index.html', polls=kumpulan_polling)
    except Exception as e:
        print(f"Error di halaman utama: {e}")
        return "Ada masalah teknis, coba refresh ya!", 500

@app.route('/buat_polling', methods=['POST'])
def buat_polling_baru():
    try:
        pertanyaan = request.form.get('pertanyaan')
        opsi_list = request.form.getlist('opsi_pilihan')
        
        # Filter yang kosong
        opsi_list = [o.strip() for o in opsi_list if o.strip()]
        
        # Validasi ketat
        if not pertanyaan or len(opsi_list) < 2:
            return "Pertanyaan wajib diisi dan minimal 2 opsi!", 400

        # Dulu saya pake ID pendek 6, tapi takut tabrakan, jadi saya panjangin jadi 8 biar aman.
        id_unik = str(uuid.uuid4())[:8]  # Panjang 8 biar lebih unik
        kumpulan_polling[id_unik] = {
            'pertanyaan': pertanyaan,
            'pilihan': opsi_list,
            'suara': [0] * len(opsi_list)
        }
        return redirect(url_for('lihat_polling', poll_id=id_unik))
    
    except Exception as e:
        print(f"Error bikin polling: {traceback.format_exc()}")
        return "Gagal membuat polling. Cek inputan kamu!", 500

@app.route('/polling/<poll_id>')
def lihat_polling(poll_id):
    try:
        if poll_id not in kumpulan_polling:
            return "Polling ga ketemu bro!", 404
        return render_template('poll.html', poll_id=poll_id, poll=kumpulan_polling[poll_id])
    except Exception as e:
        print(f"Error lihat polling: {e}")
        return "Error loading polling", 500

# ========== WEBSOCKET (SOCKET.IO) ==========
@socketio.on('join_ruangan')
def handle_join(data):
    try:
        id_ruang_voting = data.get('id_ruang_voting')
        if id_ruang_voting and id_ruang_voting in kumpulan_polling:
            join_room(id_ruang_voting)
            # Kirim data terbaru ke client yg baru gabung
            emit('update_hasil', {
                'id_ruang_voting': id_ruang_voting,
                'suara_terbaru': kumpulan_polling[id_ruang_voting]['suara']
            }, to=request.sid)
    except Exception as e:
        print(f"Error join room: {e}")

@socketio.on('kirim_suara')
def handle_vote(data):
    try:
        id_ruang_voting = data.get('id_ruang_voting')
        index_opsi = data.get('index_opsi')
        ip_user = ambil_ip_client()
        
        # Validasi 1: Apakah polling ada?
        if id_ruang_voting not in kumpulan_polling:
            emit('error_pesan', {'pesan': 'Polling udah dihapus nih!'}, to=request.sid)
            return

        polling = kumpulan_polling[id_ruang_voting]
        
        # Validasi 2: Apakah index opsi valid?
        if not (0 <= index_opsi < len(polling['pilihan'])):
            emit('error_pesan', {'pesan': 'Opsi ga valid!'}, to=request.sid)
            return

        # Validasi 3: Cegah spam (1 IP cuma boleh 1 vote per polling)
        key_blacklist = f"{ip_user}_{id_ruang_voting}"
        if daftar_blacklist_vote.get(key_blacklist, False):
            emit('error_pesan', {'pesan': 'Kamu udah vote di polling ini sebelumnya!'}, to=request.sid)
            return

        # PROSES VOTE (AMAN)
        polling['suara'][index_opsi] += 1
        daftar_blacklist_vote[key_blacklist] = True  # Tandai udah vote

        # BROADCAST ke semua orang di room polling yang sama
        emit('update_hasil', {
            'id_ruang_voting': id_ruang_voting,
            'suara_terbaru': polling['suara']
        }, room=id_ruang_voting, broadcast=True)

        # Kirim konfirmasi sukses ke si pengirim
        emit('vote_berhasil', {'pesan': 'Suara berhasil dicatat!'}, to=request.sid)

    except Exception as e:
        print(f"ERROR KRITIS DI VOTE: {traceback.format_exc()}")
        emit('error_pesan', {'pesan': 'Server error, coba lagi nanti'}, to=request.sid)

# ========== JALANKAN SERVER ==========
if __name__ == '__main__':
    print("SERVER VOTING JALAN DI http://127.0.0.1:5000")
    print("Buka dari HP pakai IP laptop, misalnya http://192.168.1.12:5000")
    socketio.run(app, debug=True, host='0.0.0.0', port=5000)