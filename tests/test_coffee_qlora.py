"""Verify action-only memory optimization against Qwen's ordinary masked loss."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
try:
    import torch
    from transformers import Qwen3VLConfig,Qwen3VLForConditionalGeneration
except ImportError:
    torch=None
from coffee_training_common import action_loss,enable_chunked_mlp,attach_training_adapter,sha


@unittest.skipIf(torch is None,'Optional training runtime is not installed')
class SparseActionLossTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(2);torch.manual_seed(7)
        config=Qwen3VLConfig(text_config={'vocab_size':128,'hidden_size':32,
            'intermediate_size':64,'num_hidden_layers':2,'num_attention_heads':4,
            'num_key_value_heads':2,'head_dim':8,'max_position_embeddings':128,
            'rope_scaling':{'rope_type':'default','mrope_section':[1,1,2]}},
            vision_config={'depth':1,'hidden_size':32,'intermediate_size':64,
                'out_hidden_size':32,'num_heads':4,'deepstack_visual_indexes':[]})
        cls.model=Qwen3VLForConditionalGeneration(config).eval()

    def test_loss_and_gradients_equal_full_masked_causal_loss(self):
        ids=torch.tensor([[10,11,12,13,14,15,16,17]])
        labels=torch.tensor([[-100,-100,-100,-100,-100,15,16,17]])
        batch={'input_ids':ids,'attention_mask':torch.ones_like(ids),'labels':labels}
        model=self.model;model.zero_grad(set_to_none=True)
        reference=model(**batch,use_cache=False).loss
        reference.backward()
        gradients={n:p.grad.clone() for n,p in model.named_parameters() if p.grad is not None}
        model.zero_grad(set_to_none=True)
        actual,count=action_loss(model,batch)
        self.assertEqual(count,3)
        self.assertTrue(torch.allclose(actual,reference,atol=1e-6,rtol=1e-6))
        actual.backward()
        for name,p in model.named_parameters():
            if name in gradients:
                self.assertIsNotNone(p.grad,name)
                self.assertTrue(torch.allclose(p.grad,gradients[name],atol=1e-6,rtol=1e-5),name)

    def test_rejects_empty_targets(self):
        with self.assertRaisesRegex(ValueError,'Missing/invalid'):
            action_loss(self.model,{'input_ids':torch.tensor([[10,11]]),'labels':torch.tensor([[-100,-100]])})

    def test_rejects_target_without_preceding_token(self):
        with self.assertRaisesRegex(ValueError,'Missing/invalid'):
            action_loss(self.model,{'input_ids':torch.tensor([[10,11]]),'labels':torch.tensor([[10,11]])})

    def test_rejects_unsupported_microbatch(self):
        with self.assertRaisesRegex(ValueError,'microbatch one'):
            action_loss(self.model,{'labels':torch.tensor([[10,11],[12,13]])})

    def test_chunking_preserves_complete_qwen_loss_and_gradients(self):
        import copy
        reference=copy.deepcopy(self.model).eval();chunked=copy.deepcopy(self.model).eval()
        self.assertEqual(enable_chunked_mlp(chunked,chunk_size=3),2)
        batch={'input_ids':torch.tensor([[10,11,12,13,14,15,16,17]]),
            'labels':torch.tensor([[-100,-100,-100,-100,-100,15,16,17]])}
        expected,_=action_loss(reference,batch);actual,_=action_loss(chunked,batch)
        self.assertTrue(torch.allclose(expected,actual,atol=1e-6,rtol=1e-6))
        expected.backward();actual.backward()
        params=dict(reference.named_parameters())
        for name,p in chunked.named_parameters():
            if p.grad is not None:
                self.assertTrue(torch.allclose(p.grad,params[name].grad,atol=1e-6,rtol=1e-5),name)

    def test_continuation_loads_exact_adapter_and_updates_without_changing_parent(self):
        import copy
        import tempfile
        from peft import get_peft_model_state_dict
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)
            original=attach_training_adapter(copy.deepcopy(self.model))
            with torch.no_grad():
                for name,p in original.named_parameters():
                    if p.requires_grad:p.fill_(0.01 if 'lora_A' in name else 0.02)
            original.save_pretrained(path,safe_serialization=True)
            checksum=sha(path/'adapter_model.safetensors')
            expected={k:v.detach().clone() for k,v in get_peft_model_state_dict(original).items()}
            resumed=attach_training_adapter(copy.deepcopy(self.model),path)
            actual=get_peft_model_state_dict(resumed)
            self.assertTrue(all(torch.equal(expected[k],actual[k]) for k in expected))
            optimizer=torch.optim.SGD([p for p in resumed.parameters() if p.requires_grad],lr=0.1)
            resumed.train();optimizer.zero_grad()
            loss,_=action_loss(resumed,{'input_ids':torch.tensor([[10,11,12,13]]),
                'labels':torch.tensor([[-100,-100,12,13]])})
            loss.backward();optimizer.step()
            after=get_peft_model_state_dict(resumed)
            self.assertTrue(any(not torch.equal(expected[k],after[k]) for k in expected))
            self.assertEqual(sha(path/'adapter_model.safetensors'),checksum)


if __name__=='__main__':unittest.main()
