import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tts


def test_names_match_loosely():
    assert tts.normalize("Alex\u2019s Speaker") == tts.normalize('alexs speaker')
    assert tts.speaker_names("Alex's speaker, office speaker, Office Speaker,") == ["Alex's speaker", 'office speaker']


def test_message_list_keeps_numbers():
    rows = [{'number': '3', 'text': 'c'}, {'number': 1, 'text': 'a'}, {'number': 2, 'text': ' '},
            {'number': 3, 'text': 'again'}, {'number': 25, 'text': 'z'}]
    assert tts.messages({'messages': rows}) == {1: 'a', 3: 'c', 25: 'z'}


def test_old_settings_still_work():
    assert tts.messages({}, {'message_1': 'a', 'message_2': ''}) == {1: 'a'}


def test_addresses():
    assert tts.address_for('garage speaker') == 'garagespeaker'


def test_server_serves_audio(tmp_path):
    (tmp_path / 'a.mp3').write_bytes(b'abc')
    server = tts.start_server(str(tmp_path))
    try:
        url = 'http://127.0.0.1:%d/a.mp3' % server.server_address[1]
        assert urllib.request.urlopen(url, timeout=5).read() == b'abc'
    finally:
        server.shutdown()
