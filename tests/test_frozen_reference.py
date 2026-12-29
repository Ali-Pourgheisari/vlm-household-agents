"""Reference archives must reject source drift and preserve independent copies."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from freeze_reference_baseline import check_identity, check_inventory, copy_checked, copy_model_manifest, digest, inventory, verify
from serve_frozen_reference import prepare_store


class FrozenReferenceTests(unittest.TestCase):
    def test_file_tampering_and_injected_code_are_detected(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);source=root/'player.py';source.write_text('original')
            recorded=inventory(root)
            source.write_text('changed')
            with self.assertRaisesRegex(ValueError,'Frozen payload changed'):
                check_inventory(root,recorded)
            source.write_text('original')
            (root/'unrequested_memory.py').write_text('injected')
            with self.assertRaisesRegex(ValueError,'unrequested_memory'):
                check_inventory(root,recorded)

    def test_external_symlinks_are_rejected_but_local_runtime_links_work(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)/'archive';root.mkdir()
            (root/'lib.so.1').write_text('runtime')
            (root/'lib.so').symlink_to('lib.so.1')
            self.assertEqual(inventory(root)['lib.so']['target'],'lib.so.1')
            (root/'mutable_environment').symlink_to(root.parent)
            with self.assertRaisesRegex(ValueError,'External symlink forbidden'):
                inventory(root)

    def test_model_alias_version_and_digest_are_required_together(self):
        version={'version':'0.40.15'};tags={'models':[{'name':'reference','digest':'correct'}]}
        check_identity(version,'correct','reference',version,tags)
        for model,expected_digest,live_version in [('other','correct',version),('reference','changed',version),('reference','correct',{'version':'different'})]:
            with self.assertRaises(ValueError):
                check_identity(version,expected_digest,model,live_version,tags)

    def test_archive_copies_do_not_follow_future_source_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);source=root/'source';destination=root/'archive/copy'
            source.write_text('original');expected=digest(source)
            copy_checked(source,destination,expected)
            source.write_text('later change')
            self.assertEqual(destination.read_text(),'original')
            with self.assertRaisesRegex(ValueError,'hash mismatch'):
                copy_checked(source,root/'bad-copy',expected)

    def test_content_addressed_manifest_links_are_copied_independently(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);store=root/'models';blob=store/'blobs/manifest'
            blob.parent.mkdir(parents=True);blob.write_text('original model manifest')
            alias=store/'manifests-v2/model/tag';alias.parent.mkdir(parents=True)
            alias.symlink_to('../../blobs/manifest')
            destination=root/'archive'
            copy_model_manifest(alias,store,destination,digest(blob))
            self.assertTrue((destination/alias.relative_to(store)).is_symlink())
            blob.write_text('changed live tag')
            self.assertEqual((destination/alias.relative_to(store)).read_text(),'original model manifest')
            inventory(destination)

    def test_serving_store_separates_writable_metadata_from_archived_blobs(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);source=root/'archive';blob=source/'blobs/manifest'
            blob.parent.mkdir(parents=True);blob.write_text('frozen')
            alias=source/'manifests-v2/model/tag';alias.parent.mkdir(parents=True)
            alias.symlink_to('../../blobs/manifest')
            before=inventory(source)
            store=prepare_store(source,root/'working')
            self.assertTrue((store/'blobs/manifest').is_symlink())
            self.assertEqual((store/'manifests-v2/model/tag').read_text(),'frozen')
            (store/'manifests/new-cache').write_text('writable metadata')
            (store/'blobs/manifest').unlink()
            self.assertEqual(inventory(source),before)
            with self.assertRaises(FileExistsError):prepare_store(source,root/'working')

    def test_catalog_lock_detects_manifest_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'payload').mkdir();(root/'payload/code.py').write_text('reference')
            manifest=root/'manifest.json'
            manifest.write_text(json.dumps({'name':'test','model_digest':'model','payload':inventory(root/'payload')}))
            lock=root/'lock.json';lock.write_text(json.dumps({'artifact_root':str(root),'manifest_sha256':digest(manifest)}))
            self.assertTrue(verify(lock)['verified'])
            manifest.write_text(manifest.read_text()+' ')
            with self.assertRaisesRegex(ValueError,'catalog lock'):
                verify(lock)


if __name__=='__main__':unittest.main()
