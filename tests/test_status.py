import os
import sys
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import speaker_node
import tts


def test_ready_only_when_the_speaker_answers(tmp_path):
    good, silent = mock.MagicMock(), mock.MagicMock()
    good.status.volume_level = 0.4
    silent.wait.side_effect = RuntimeError('timeout')
    good_node = mock.MagicMock(speaker_name='good')
    silent_node = mock.MagicMock(speaker_name='silent')
    gone_node = mock.MagicMock(speaker_name='gone')
    ctl = mock.MagicMock(casts={}, browser=None, speakers={'a': good_node, 'b': silent_node, 'c': gone_node},
                         params={'speakers': 'good'}, persist_dir=str(tmp_path))
    with mock.patch.object(tts, 'find_casts', return_value=({'good': good, 'silent': silent}, None)), \
            mock.patch.object(speaker_node, 'add_speaker'):
        speaker_node.find(ctl)
    good_node.setDriver.assert_any_call('ST', 1, force=True)
    silent_node.setDriver.assert_any_call('ST', 0, force=True)
    gone_node.setDriver.assert_any_call('ST', 0, force=True)
    assert ctl.casts == {'good': good}
    silent.disconnect.assert_called_once()
    assert ctl.problems == {'silent': 'not answering', 'gone': 'not found'}
